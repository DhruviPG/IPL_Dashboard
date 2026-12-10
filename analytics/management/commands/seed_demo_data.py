from datetime import date, timedelta

from django.core.management.base import BaseCommand
from django.db import transaction

from analytics.models import Delivery, Match, Player, Season, Team, Venue


class Command(BaseCommand):
    help = 'Load deterministic demonstration data for local development.'

    @transaction.atomic
    def handle(self, *args, **options):
        teams = {}
        for name, short_name in (
            ('Mumbai Indians', 'MI'),
            ('Chennai Super Kings', 'CSK'),
            ('Royal Challengers Bengaluru', 'RCB'),
            ('Kolkata Knight Riders', 'KKR'),
        ):
            teams[name], _ = Team.objects.get_or_create(
                name=name, defaults={'short_name': short_name}
            )

        venues = {}
        for name, city in (
            ('Wankhede Stadium', 'Mumbai'),
            ('M. Chinnaswamy Stadium', 'Bengaluru'),
            ('MA Chidambaram Stadium', 'Chennai'),
        ):
            venues[name], _ = Venue.objects.get_or_create(name=name, defaults={'city': city})

        players = {}
        for name, team_name in (
            ('Arjun Mehta', 'Mumbai Indians'),
            ('Ravi Nair', 'Mumbai Indians'),
            ('Dev Sharma', 'Chennai Super Kings'),
            ('Karan Iyer', 'Chennai Super Kings'),
            ('Vikram Rao', 'Royal Challengers Bengaluru'),
            ('Nikhil Das', 'Royal Challengers Bengaluru'),
            ('Aman Kapoor', 'Kolkata Knight Riders'),
            ('Sahil Verma', 'Kolkata Knight Riders'),
        ):
            players[name], _ = Player.objects.get_or_create(
                name=name, defaults={'team': teams[team_name]}
            )

        season, _ = Season.objects.get_or_create(year=2024)
        pairings = [
            ('Mumbai Indians', 'Chennai Super Kings', 'Mumbai Indians', 'Wankhede Stadium'),
            ('Royal Challengers Bengaluru', 'Kolkata Knight Riders', 'Kolkata Knight Riders', 'M. Chinnaswamy Stadium'),
            ('Chennai Super Kings', 'Royal Challengers Bengaluru', 'Chennai Super Kings', 'MA Chidambaram Stadium'),
            ('Kolkata Knight Riders', 'Mumbai Indians', 'Mumbai Indians', 'Wankhede Stadium'),
            ('Mumbai Indians', 'Royal Challengers Bengaluru', 'Royal Challengers Bengaluru', 'Wankhede Stadium'),
            ('Chennai Super Kings', 'Kolkata Knight Riders', 'Kolkata Knight Riders', 'MA Chidambaram Stadium'),
        ]
        match_count = 0
        delivery_count = 0
        start = date(2024, 3, 22)
        for index in range(18):
            team1_name, team2_name, winner_name, venue_name = pairings[index % len(pairings)]
            external_id = f'demo-2024-{index + 1:02d}'
            match, _ = Match.objects.update_or_create(
                external_id=external_id,
                defaults={
                    'season': season,
                    'date': start + timedelta(days=index * 4),
                    'venue': venues[venue_name],
                    'team1': teams[team1_name],
                    'team2': teams[team2_name],
                    'toss_winner': teams[team1_name] if index % 2 == 0 else teams[team2_name],
                    'toss_decision': 'bat' if index % 3 == 0 else 'field',
                    'winner': teams[winner_name],
                    'result': 'Demo result',
                },
            )
            match_count += 1
            batter_names = [name for name, team in (
                ('Arjun Mehta', 'Mumbai Indians'), ('Ravi Nair', 'Mumbai Indians'),
                ('Dev Sharma', 'Chennai Super Kings'), ('Karan Iyer', 'Chennai Super Kings'),
                ('Vikram Rao', 'Royal Challengers Bengaluru'), ('Nikhil Das', 'Royal Challengers Bengaluru'),
                ('Aman Kapoor', 'Kolkata Knight Riders'), ('Sahil Verma', 'Kolkata Knight Riders'),
            ) if team == team1_name]
            bowler_names = [name for name, team in (
                ('Arjun Mehta', 'Mumbai Indians'), ('Ravi Nair', 'Mumbai Indians'),
                ('Dev Sharma', 'Chennai Super Kings'), ('Karan Iyer', 'Chennai Super Kings'),
                ('Vikram Rao', 'Royal Challengers Bengaluru'), ('Nikhil Das', 'Royal Challengers Bengaluru'),
                ('Aman Kapoor', 'Kolkata Knight Riders'), ('Sahil Verma', 'Kolkata Knight Riders'),
            ) if team == team2_name]
            if not batter_names or not bowler_names:
                continue
            for ball in range(1, 13):
                _, created = Delivery.objects.update_or_create(
                    match=match, innings=1, over=(ball - 1) // 6, ball=((ball - 1) % 6) + 1,
                    defaults={
                        'batter': players[batter_names[ball % len(batter_names)]],
                        'bowler': players[bowler_names[ball % len(bowler_names)]],
                        'batting_team': teams[team1_name],
                        'batsman_runs': (ball + index) % 4,
                        'extra_runs': 1 if ball % 11 == 0 else 0,
                        'total_runs': (ball + index) % 4 + (1 if ball % 11 == 0 else 0),
                        'is_wicket': ball in (7, 12),
                    },
                )
                delivery_count += int(created)
        self.stdout.write(self.style.SUCCESS(
            f'Demo data ready: {match_count} matches and {delivery_count} deliveries.'
        ))
