import json
import urllib.error
import urllib.request
import zipfile
from datetime import date
from io import BytesIO
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from analytics.models import DatasetImport, Delivery, Match, Player, Season, Team, Venue


DATA_URL = 'https://cricsheet.org/downloads/ipl_json.zip'
SOURCE_CREDIT = (
    'Data: Cricsheet (https://cricsheet.org/), licensed under ODC-By 1.0 '
    '(https://opendatacommons.org/licenses/by/1-0/).'
)
MAX_ARCHIVE_SIZE = 50 * 1024 * 1024
MAX_UNCOMPRESSED_SIZE = 500 * 1024 * 1024


class Command(BaseCommand):
    help = 'Import real IPL match and ball-by-ball data from Cricsheet.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--archive',
            help='Use a previously downloaded Cricsheet IPL JSON ZIP archive.',
        )

    def handle(self, *args, **options):
        archive_bytes = self._get_archive(options['archive'])
        try:
            archive = zipfile.ZipFile(BytesIO(archive_bytes))
        except zipfile.BadZipFile as exc:
            raise CommandError('The Cricsheet download is not a valid ZIP archive.') from exc

        json_files = sorted(
            name for name in archive.namelist()
            if name.lower().endswith('.json') and not name.endswith('/')
        )
        if not json_files:
            raise CommandError('The archive contains no JSON match files.')
        if sum(item.file_size for item in archive.infolist()) > MAX_UNCOMPRESSED_SIZE:
            raise CommandError('The archive expands beyond the 500 MB safety limit.')
        try:
            license_text = archive.read('LICENSE.txt').decode('utf-8')
        except (KeyError, UnicodeDecodeError) as exc:
            raise CommandError('The archive is missing its readable license file.') from exc
        if 'ODC Attribution License' not in license_text:
            raise CommandError('The archive license does not match Cricsheet ODC-By data.')

        match_count = 0
        delivery_count = 0
        teams = {}
        players = {}
        venues = {}
        seasons = {}

        with transaction.atomic():
            for name in json_files:
                try:
                    data = json.loads(archive.read(name))
                except (json.JSONDecodeError, UnicodeDecodeError, zipfile.BadZipFile) as exc:
                    raise CommandError(f'Cannot read match file {name}: {exc}') from exc

                info = data.get('info', {})
                match_teams = info.get('teams', [])
                match_dates = info.get('dates', [])
                if (
                    info.get('match_type') != 'T20'
                    or info.get('event', {}).get('name') != 'Indian Premier League'
                    or len(match_teams) != 2
                    or not match_dates
                ):
                    raise CommandError(f'Unexpected IPL match data in {name}.')

                try:
                    match_date = date.fromisoformat(str(match_dates[0]))
                except ValueError as exc:
                    raise CommandError(f'Invalid match date in {name}.') from exc

                season_year = match_date.year
                season = seasons.get(season_year)
                if season is None:
                    season, _ = Season.objects.get_or_create(year=season_year)
                    seasons[season_year] = season

                match_team_objects = []
                for team_name in match_teams:
                    team = teams.get(team_name)
                    if team is None:
                        team, _ = Team.objects.get_or_create(name=team_name)
                        teams[team_name] = team
                    match_team_objects.append(team)

                venue = None
                venue_name = info.get('venue')
                if venue_name:
                    venue = venues.get(venue_name)
                    if venue is None:
                        venue, _ = Venue.objects.get_or_create(
                            name=venue_name,
                            defaults={'city': info.get('city', '')},
                        )
                        venues[venue_name] = venue

                def player_for(player_name):
                    player = players.get(player_name)
                    if player is None:
                        player, _ = Player.objects.get_or_create(name=player_name)
                        players[player_name] = player
                    return player

                player_of_match_names = info.get('player_of_match', [])
                player_of_match = (
                    player_for(player_of_match_names[0])
                    if player_of_match_names else None
                )
                toss = info.get('toss', {})
                toss_winner_name = toss.get('winner')
                toss_winner = (
                    teams.get(toss_winner_name)
                    if toss_winner_name in teams else None
                )
                outcome = info.get('outcome', {})
                winner_name = outcome.get('winner')
                winner = teams.get(winner_name) if winner_name in teams else None
                result = self._result_text(outcome)

                match, _ = Match.objects.update_or_create(
                    external_id=Path(name).stem,
                    defaults={
                        'season': season,
                        'date': match_date,
                        'venue': venue,
                        'team1': match_team_objects[0],
                        'team2': match_team_objects[1],
                        'toss_winner': toss_winner,
                        'toss_decision': toss.get('decision', ''),
                        'winner': winner,
                        'player_of_match': player_of_match,
                        'result': result,
                    },
                )

                Delivery.objects.filter(match=match).delete()
                match_deliveries = []
                for innings_number, innings in enumerate(data.get('innings', []), start=1):
                    batting_team = teams.get(innings.get('team'))
                    if batting_team is None:
                        raise CommandError(f'Unknown batting team in {name}.')
                    for over_data in innings.get('overs', []):
                        over_number = int(over_data['over'])
                        for ball_number, delivery in enumerate(
                            over_data.get('deliveries', []), start=1
                        ):
                            runs = delivery.get('runs', {})
                            match_deliveries.append(Delivery(
                                match=match,
                                innings=innings_number,
                                over=over_number,
                                ball=ball_number,
                                batter=player_for(delivery['batter']),
                                bowler=player_for(delivery['bowler']),
                                batting_team=batting_team,
                                batsman_runs=int(runs.get('batter', 0)),
                                extra_runs=int(runs.get('extras', 0)),
                                total_runs=int(runs.get('total', 0)),
                                is_wicket=bool(delivery.get('wickets')),
                            ))
                if match_deliveries:
                    Delivery.objects.bulk_create(match_deliveries, batch_size=1000)
                    delivery_count += len(match_deliveries)
                match_count += 1

            DatasetImport.objects.create(
                file_name='Cricsheet IPL JSON archive',
                status='success',
                rows_processed=match_count,
                message=f'{SOURCE_CREDIT} Imported {delivery_count} deliveries.',
            )

        self.stdout.write(self.style.SUCCESS(
            f'Imported {match_count:,} Cricsheet IPL matches and '
            f'{delivery_count:,} deliveries. {SOURCE_CREDIT}'
        ))

    @staticmethod
    def _get_archive(archive_path):
        if archive_path:
            try:
                archive_bytes = Path(archive_path).read_bytes()
            except OSError as exc:
                raise CommandError(f'Cannot read archive {archive_path}: {exc}') from exc
        else:
            try:
                request = urllib.request.Request(
                    DATA_URL,
                    headers={'User-Agent': 'IPL-Analytics-Django/1.0'},
                )
                with urllib.request.urlopen(request, timeout=60) as response:
                    archive_bytes = response.read(MAX_ARCHIVE_SIZE + 1)
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                raise CommandError(f'Could not download Cricsheet data: {exc}') from exc

        if len(archive_bytes) > MAX_ARCHIVE_SIZE:
            raise CommandError('The archive exceeds the 50 MB download safety limit.')
        return archive_bytes

    @staticmethod
    def _result_text(outcome):
        by = outcome.get('by', {})
        if 'runs' in by:
            result = f"Won by {by['runs']} runs"
        elif 'wickets' in by:
            result = f"Won by {by['wickets']} wickets"
        elif outcome.get('result'):
            result = str(outcome['result']).replace('_', ' ').title()
        else:
            result = ''

        method = outcome.get('method')
        if method:
            result = f'{result} ({method})' if result else str(method)
        if outcome.get('super_over'):
            result = f'{result} (Super Over)' if result else 'Super Over'
        return result[:100]
