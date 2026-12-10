import csv
import io
import json
from datetime import datetime
from urllib.parse import urlsplit

from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth import login
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.db import transaction
from django.db.models import Count, Q, Sum, Avg, F, Value, IntegerField
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme

from .models import DatasetImport, Delivery, Match, Player, PredictionRecord, Season, Team, Venue
from .ml import predict_outcome, OUTCOME_METADATA


def user_panel_required(view):
    def wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect(f'/login/?next={request.path}')
        if request.user.is_staff:
            return redirect('access_denied')
        return view(request, *args, **kwargs)
    wrapped.__name__ = view.__name__
    wrapped.__doc__ = view.__doc__
    return wrapped


def access_denied(request):
    return render(request, 'registration/access_denied.html', status=403)


def about(request):
    return render(request, 'analytics/about.html')


def register(request):
    if request.user.is_authenticated:
        return redirect('/admin/' if request.user.is_staff else 'dashboard')
    form = UserCreationForm(request.POST or None)
    for field in form.fields.values():
        field.widget.attrs['class'] = 'form-control'
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Account created. You can now sign in.')
        return redirect('login')
    return render(request, 'registration/register.html', {'form': form})


def login_view(request):
    if request.user.is_authenticated:
        return redirect('/admin/' if request.user.is_staff else 'dashboard')
    form = AuthenticationForm(request, data=request.POST or None)
    for field in form.fields.values():
        field.widget.attrs['class'] = 'form-control'
    if request.method == 'POST' and form.is_valid():
        user = form.get_user()
        login(request, user)
        redirect_to = request.POST.get('next') or request.GET.get('next')
        redirect_path = urlsplit(redirect_to or '').path
        admin_path = redirect_path == '/admin' or redirect_path.startswith('/admin/')
        if (
            redirect_to
            and url_has_allowed_host_and_scheme(
                redirect_to,
                allowed_hosts={request.get_host()},
                require_https=request.is_secure(),
            )
            and not (admin_path and not user.is_staff)
        ):
            return redirect(redirect_to)
        return redirect('/admin/' if user.is_staff else 'dashboard')
    return render(request, 'registration/login.html', {
        'form': form,
        'next': request.GET.get('next', ''),
    })


@user_panel_required
def dashboard(request):
    season_id = request.GET.get('season')
    matches = Match.objects.select_related('season', 'team1', 'team2', 'winner')
    if season_id:
        matches = matches.filter(season_id=season_id)
    wins = matches.values('winner__name').annotate(total=Count('id')).order_by('-total')
    context = {
        'matches': matches,
        'seasons': Season.objects.order_by('-year'),
        'selected_season': season_id,
        'total_matches': matches.count(),
        'season_count': Season.objects.count(),
        'team_count': Team.objects.count(),
        'venue_count': Venue.objects.count(),
        'win_labels': json.dumps([row['winner__name'] or 'No result' for row in wins[:8]]),
        'win_values': [row['total'] for row in wins[:8]],
    }
    return render(request, 'analytics/dashboard.html', context)


@user_panel_required
def match_explorer(request):
    query = request.GET.get('q', '').strip()
    matches = Match.objects.select_related('season', 'team1', 'team2', 'venue', 'winner')
    if query:
        matches = matches.filter(team1__name__icontains=query) | matches.filter(team2__name__icontains=query)
    return render(request, 'analytics/explorer.html', {'matches': matches.order_by('-date')[:100], 'query': query})


@login_required
@user_passes_test(lambda user: user.is_staff)
def import_data(request):
    if request.method == 'POST':
        uploaded = request.FILES.get('csv_file')
        if not uploaded or not uploaded.name.lower().endswith('.csv'):
            messages.error(request, 'Please select a CSV file.')
            return redirect('import_data')
        if uploaded.size > 25 * 1024 * 1024:
            messages.error(request, 'CSV files must be smaller than 25 MB.')
            return redirect('import_data')
        dataset_type = request.POST.get('dataset_type', 'matches')
        record = DatasetImport.objects.create(file_name=uploaded.name, created_by=request.user)
        processed = rejected = 0
        try:
            text = uploaded.read().decode('utf-8-sig')
            reader = csv.DictReader(io.StringIO(text))
            required = ({'match_id', 'season', 'team1', 'team2', 'winner'} if dataset_type == 'matches'
                        else {'match_id', 'innings', 'over', 'ball', 'batter', 'bowler',
                             'batting_team', 'batsman_runs', 'extra_runs', 'total_runs', 'is_wicket'})
            missing = required - set(reader.fieldnames or [])
            if missing:
                raise ValueError(f'Missing required columns: {", ".join(sorted(missing))}')
            with transaction.atomic():
                for row in reader:
                    try:
                        if dataset_type == 'deliveries':
                            match = Match.objects.get(external_id=row['match_id'].strip())
                            batting_team, _ = Team.objects.get_or_create(name=row['batting_team'].strip())
                            batter, _ = Player.objects.get_or_create(name=row['batter'].strip())
                            bowler, _ = Player.objects.get_or_create(name=row['bowler'].strip())
                            Delivery.objects.update_or_create(
                                match=match, innings=int(row['innings']), over=int(row['over']),
                                ball=int(row['ball']), defaults={
                                    'batting_team': batting_team, 'batter': batter, 'bowler': bowler,
                                    'batsman_runs': int(row['batsman_runs']),
                                    'extra_runs': int(row['extra_runs']),
                                    'total_runs': int(row['total_runs']),
                                    'is_wicket': row['is_wicket'].strip().lower() in {'1', 'true', 'yes'},
                                })
                            processed += 1
                            continue
                        season, _ = Season.objects.get_or_create(year=int(row['season']))
                        team1, _ = Team.objects.get_or_create(name=row['team1'].strip())
                        team2, _ = Team.objects.get_or_create(name=row['team2'].strip())
                        winner = None
                        if row.get('winner', '').strip():
                            winner, _ = Team.objects.get_or_create(name=row['winner'].strip())
                        venue = None
                        if row.get('venue', '').strip():
                            venue, _ = Venue.objects.get_or_create(name=row['venue'].strip())
                        date = datetime.strptime(row['date'], '%Y-%m-%d').date() if row.get('date') else None
                        Match.objects.update_or_create(
                            external_id=row['match_id'].strip(),
                            defaults={'season': season, 'team1': team1, 'team2': team2,
                                      'winner': winner, 'venue': venue, 'date': date,
                                      'toss_decision': row.get('toss_decision', '').strip()},
                        )
                        processed += 1
                    except (ValueError, KeyError, Match.DoesNotExist):
                        rejected += 1
            record.status, record.rows_processed, record.rows_rejected = 'success', processed, rejected
            record.message = 'Import completed successfully.'
            record.save()
            messages.success(request, f'Imported {processed} matches ({rejected} rejected).')
        except (UnicodeDecodeError, ValueError) as exc:
            record.status, record.message = 'failed', str(exc)
            record.save()
            messages.error(request, str(exc))
    return render(request, 'analytics/import.html', {'imports': DatasetImport.objects.order_by('-created_at')[:10]})


@user_panel_required
def predict(request):
    result = None
    if request.method == 'POST':
        prediction_type = request.POST.get('prediction_type', 'score')
        if prediction_type == 'outcome':
            try:
                result = predict_outcome(
                    team1=request.POST.get('team1', ''),
                    team2=request.POST.get('team2', ''),
                    venue=request.POST.get('venue', ''),
                    toss_winner=request.POST.get('toss_winner', ''),
                    toss_decision=request.POST.get('toss_decision', ''),
                )
                result['label'] = 'Model win probabilities'
            except (FileNotFoundError, ValueError) as exc:
                messages.warning(request, str(exc))
        else:
            try:
                wickets = int(request.POST.get('wickets', 0))
                recent_runs = int(request.POST.get('recent_runs', 0))
                if not 0 <= wickets <= 10 or recent_runs < 0:
                    raise ValueError
                runs = 160 - wickets * 5 + recent_runs // 6
                result = {'label': 'Baseline estimate (not a trained model)', 'value': max(80, runs), 'unit': 'runs'}
            except (TypeError, ValueError):
                messages.error(request, 'Enter valid wickets and recent-runs values.')
        PredictionRecord.objects.create(user=request.user, prediction_type=prediction_type,
                                         inputs=dict(request.POST.items()), result=result)
    return render(request, 'analytics/predict.html', {
        'result': result, 'teams': Team.objects.order_by('name'),
        'model_available': OUTCOME_METADATA.exists(),
    })


@user_panel_required
def prediction_history(request):
    return render(request, 'analytics/history.html',
                  {'predictions': PredictionRecord.objects.filter(user=request.user).order_by('-created_at')})


@user_panel_required
def season_insights(request):
    season_id = request.GET.get('season')
    matches = Match.objects.select_related('season', 'winner')
    if season_id:
        matches = matches.filter(season_id=season_id)
    rows = (matches.values('season__year')
            .annotate(matches=Count('id'), completed=Count('winner'),
                      wins=Count('winner'))
            .order_by('season__year'))
    team_rows = (matches.values('winner__name').annotate(wins=Count('id'))
                 .exclude(winner__name__isnull=True).order_by('-wins', 'winner__name')[:20])
    return render(request, 'analytics/insights.html', {
        'seasons': Season.objects.order_by('-year'),
        'selected_season': season_id,
        'season_rows': rows,
        'team_rows': team_rows,
        'has_deliveries': Match.objects.filter(deliveries__isnull=False).exists(),
        'season_chart_labels': json.dumps([row['season__year'] for row in rows]),
        'season_chart_values': json.dumps([row['matches'] for row in rows]),
        'team_chart_labels': json.dumps([row['winner__name'] for row in team_rows]),
        'team_chart_values': json.dumps([row['wins'] for row in team_rows]),
    })


@user_panel_required
def venue_impact(request):
    venue_id = request.GET.get('venue')
    matches = Match.objects.select_related('venue', 'winner', 'team1', 'team2')
    if venue_id:
        matches = matches.filter(venue_id=venue_id)
    rows = (matches.values('venue__name')
            .annotate(matches=Count('id'), completed=Count('winner'))
            .exclude(venue__name__isnull=True).order_by('-matches', 'venue__name'))
    toss_rows = (matches.values('toss_decision')
                 .exclude(toss_decision='').annotate(total=Count('id')).order_by('-total'))
    return render(request, 'analytics/venues.html', {
        'venues': Venue.objects.order_by('name'), 'selected_venue': venue_id,
        'venue_rows': rows, 'toss_rows': toss_rows,
        'has_deliveries': Match.objects.filter(deliveries__isnull=False).exists(),
        'venue_chart_labels': json.dumps([row['venue__name'] for row in rows]),
        'venue_chart_values': json.dumps([row['matches'] for row in rows]),
        'toss_chart_labels': json.dumps([row['toss_decision'] for row in toss_rows]),
        'toss_chart_values': json.dumps([row['total'] for row in toss_rows]),
    })


@user_panel_required
def head_to_head(request):
    team1_id, team2_id = request.GET.get('team1'), request.GET.get('team2')
    teams = Team.objects.order_by('name')
    matches = Match.objects.none()
    summary = None
    if team1_id and team2_id and team1_id != team2_id:
        matches = (Match.objects.filter(
            Q(team1_id=team1_id, team2_id=team2_id) |
            Q(team1_id=team2_id, team2_id=team1_id))
            .select_related('season', 'venue', 'winner').order_by('-date', '-id'))
        summary = {
            'total': matches.count(),
            'team1_wins': matches.filter(winner_id=team1_id).count(),
            'team2_wins': matches.filter(winner_id=team2_id).count(),
            'undecided': matches.filter(winner__isnull=True).count(),
        }
    return render(request, 'analytics/head_to_head.html', {
        'teams': teams, 'team1_id': team1_id, 'team2_id': team2_id,
        'summary': summary, 'matches': matches[:25],
    })


@user_panel_required
def player_tracker(request):
    player_id = request.GET.get('player')
    players = Team.objects.none()
    from .models import Player
    player_list = Player.objects.order_by('name')
    selected = None
    batting = bowling = []
    if player_id:
        selected = Player.objects.filter(pk=player_id).first()
        if selected:
            batting = (selected.balls_faced.values('match__season__year')
                       .annotate(runs=Sum('batsman_runs'), balls=Count('id'))
                       .order_by('match__season__year'))
            bowling = (selected.balls_bowled.values('match__season__year')
                       .annotate(wickets=Count('id', filter=Q(is_wicket=True)),
                                 runs=Sum('total_runs'))
                       .order_by('match__season__year'))
    return render(request, 'analytics/players.html', {
        'players': player_list, 'selected_player': selected,
        'batting': batting, 'bowling': bowling,
    })


@user_panel_required
def cap_tracker(request):
    season_id = request.GET.get('season')
    deliveries = Delivery.objects.select_related('batter', 'bowler', 'match')
    if season_id:
        deliveries = deliveries.filter(match__season_id=season_id)
    orange_cap = (deliveries.values('batter__name')
                  .annotate(runs=Sum('batsman_runs'), balls=Count('id'))
                  .order_by('-runs', 'batter__name')[:20])
    purple_cap = (deliveries.values('bowler__name')
                  .annotate(wickets=Count('id', filter=Q(is_wicket=True)),
                            runs_conceded=Sum('total_runs'), balls=Count('id'))
                  .order_by('-wickets', 'runs_conceded', 'bowler__name')[:20])
    return render(request, 'analytics/caps.html', {
        'seasons': Season.objects.order_by('-year'), 'selected_season': season_id,
        'orange_cap': orange_cap, 'purple_cap': purple_cap,
        'has_deliveries': deliveries.exists(),
        'orange_chart_labels': json.dumps([row['batter__name'] for row in orange_cap]),
        'orange_chart_values': json.dumps([row['runs'] for row in orange_cap]),
        'purple_chart_labels': json.dumps([row['bowler__name'] for row in purple_cap]),
        'purple_chart_values': json.dumps([row['wickets'] for row in purple_cap]),
    })


def _player_scores(team_ids=None):
    players = Player.objects.all()
    if team_ids:
        players = players.filter(team_id__in=team_ids)
    scores = []
    for player in players:
        batting = player.balls_faced.aggregate(
            runs=Sum('batsman_runs'), balls=Count('id')
        )
        bowling = player.balls_bowled.aggregate(
            wickets=Count('id', filter=Q(is_wicket=True)),
            conceded=Sum('total_runs'),
            balls=Count('id'),
        )
        runs = batting['runs'] or 0
        wickets = bowling['wickets'] or 0
        balls = batting['balls'] or 0
        score = runs + wickets * 20
        scores.append({
            'name': player.name,
            'team': player.team.name if player.team else 'Unknown',
            'runs': runs,
            'wickets': wickets,
            'balls': balls,
            'score': score,
            'explanation': f'{runs} batting runs and {wickets} wickets in imported deliveries',
        })
    return sorted(scores, key=lambda item: (-item['score'], -item['runs'], item['name']))


@user_panel_required
def recommendations(request):
    team_id = request.GET.get('team')
    team_ids = [team_id] if team_id else None
    pool = _player_scores(team_ids)
    selected = pool[:11]
    return render(request, 'analytics/recommendations.html', {
        'teams': Team.objects.order_by('name'),
        'selected_team': team_id,
        'players': selected,
        'eligible_count': len(pool),
        'is_complete': len(selected) == 11,
        'captain': selected[0] if selected else None,
        'vice_captain': selected[1] if len(selected) > 1 else None,
    })
