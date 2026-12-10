import json
import os
import tempfile
import zipfile
from io import BytesIO, StringIO

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from .models import DatasetImport, Delivery, Match, Season, Team


class DashboardTests(TestCase):
    def setUp(self):
        User.objects.create_user(username='analyst', password='safe-password')
        season = Season.objects.create(year=2024)
        team1 = Team.objects.create(name='Mumbai Indians')
        team2 = Team.objects.create(name='Chennai Super Kings')
        Match.objects.create(external_id='m1', season=season, team1=team1, team2=team2, winner=team1)

    def test_dashboard_requires_login(self):
        response = self.client.get(reverse('dashboard'))
        self.assertRedirects(response, '/login/?next=/')

    def test_dashboard_uses_database_metrics(self):
        self.client.login(username='analyst', password='safe-password')
        response = self.client.get(reverse('dashboard'))
        self.assertContains(response, '1')
        self.assertContains(response, 'Mumbai Indians')

    def test_sidebar_shows_signed_in_user_panel(self):
        self.client.login(username='analyst', password='safe-password')
        response = self.client.get(reverse('dashboard'))
        self.assertContains(response, 'sidebar-user')
        self.assertContains(response, 'analyst')
        self.assertContains(response, 'IPL analyst')
        self.assertContains(response, 'Sign out')

    def test_cricsheet_import_is_repeatable_and_keeps_source_attribution(self):
        match_data = {
            'info': {
                'match_type': 'T20',
                'event': {'name': 'Indian Premier League'},
                'dates': ['2024-04-01'],
                'teams': ['Mumbai Indians', 'Chennai Super Kings'],
                'venue': 'Wankhede Stadium',
                'city': 'Mumbai',
                'players': {
                    'Mumbai Indians': ['Rohit Sharma'],
                    'Chennai Super Kings': ['Deepak Chahar'],
                },
                'toss': {'winner': 'Mumbai Indians', 'decision': 'bat'},
                'outcome': {'winner': 'Mumbai Indians', 'by': {'runs': 5}},
                'player_of_match': ['Rohit Sharma'],
                'season': 2024,
            },
            'innings': [{
                'team': 'Mumbai Indians',
                'overs': [{
                    'over': 0,
                    'deliveries': [
                        {
                            'batter': 'Rohit Sharma',
                            'bowler': 'Deepak Chahar',
                            'runs': {'batter': 4, 'extras': 0, 'total': 4},
                        },
                        {
                            'batter': 'Rohit Sharma',
                            'bowler': 'Deepak Chahar',
                            'runs': {'batter': 0, 'extras': 1, 'total': 1},
                            'extras': {'wides': 1},
                        },
                    ],
                }],
            }],
        }
        archive_file = tempfile.NamedTemporaryFile(suffix='.zip', delete=False)
        archive_file.close()
        try:
            with zipfile.ZipFile(archive_file.name, 'w') as archive:
                archive.writestr('LICENSE.txt', 'ODC Attribution License')
                archive.writestr('999001.json', json.dumps(match_data))

            for _ in range(2):
                call_command(
                    'import_cricsheet',
                    archive=archive_file.name,
                    stdout=StringIO(),
                )
        finally:
            os.unlink(archive_file.name)

        match = Match.objects.get(external_id='999001')
        self.assertEqual(Match.objects.count(), 2)
        self.assertEqual(Delivery.objects.filter(match=match).count(), 2)
        self.assertEqual(match.result, 'Won by 5 runs')
        self.assertEqual(match.player_of_match.name, 'Rohit Sharma')
        self.assertEqual(
            DatasetImport.objects.filter(file_name='Cricsheet IPL JSON archive').count(),
            2,
        )
        self.assertIn(
            'https://cricsheet.org/',
            DatasetImport.objects.filter(
                file_name='Cricsheet IPL JSON archive'
            ).latest('id').message,
        )

    def test_delivery_import_rejects_unknown_match_without_server_error(self):
        admin = User.objects.create_user(username='staff', password='safe-password', is_staff=True)
        self.client.login(username='staff', password='safe-password')
        from django.core.files.uploadedfile import SimpleUploadedFile
        upload = SimpleUploadedFile(
            'deliveries.csv',
            b'match_id,innings,over,ball,batter,bowler,batting_team,batsman_runs,extra_runs,total_runs,is_wicket\nunknown,1,0,1,A,B,Mumbai Indians,1,0,1,false\n',
            content_type='text/csv',
        )
        response = self.client.post(reverse('import_data'), {'dataset_type': 'deliveries', 'csv_file': upload})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Delivery.objects.count(), 0)

    def test_recommendations_page_is_database_backed(self):
        self.client.login(username='analyst', password='safe-password')
        response = self.client.get(reverse('recommendations'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Import delivery-level data')

    def test_logout_uses_post_and_redirects(self):
        self.client.login(username='analyst', password='safe-password')
        response = self.client.post(reverse('logout'))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], '/')

    def test_staff_login_redirects_to_admin(self):
        User.objects.create_user(
            username='staff-login', password='safe-password', is_staff=True
        )
        response = self.client.post(
            reverse('login'),
            {'username': 'staff-login', 'password': 'safe-password'},
        )
        self.assertRedirects(response, '/admin/', fetch_redirect_response=False)

    def test_normal_login_redirects_to_dashboard(self):
        response = self.client.post(
            reverse('login'),
            {'username': 'analyst', 'password': 'safe-password'},
        )
        self.assertRedirects(response, '/', fetch_redirect_response=False)

    def test_registration_creates_account_that_can_sign_in(self):
        response = self.client.post(
            reverse('register'),
            {
                'username': 'new-analyst',
                'password1': 'Valid-passphrase-749!',
                'password2': 'Valid-passphrase-749!',
            },
        )
        self.assertRedirects(response, reverse('login'), fetch_redirect_response=False)
        self.assertTrue(User.objects.filter(username='new-analyst').exists())

        response = self.client.post(
            reverse('login'),
            {'username': 'new-analyst', 'password': 'Valid-passphrase-749!'},
        )
        self.assertRedirects(response, '/', fetch_redirect_response=False)
        self.assertEqual(str(self.client.session['_auth_user_id']), str(
            User.objects.get(username='new-analyst').pk
        ))

    def test_registration_shows_validation_errors(self):
        response = self.client.post(
            reverse('register'),
            {
                'username': 'new-analyst',
                'password1': 'short',
                'password2': 'different',
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='new-analyst').exists())
        self.assertContains(response, 'errorlist')

    def test_login_redirects_to_safe_next_url(self):
        response = self.client.post(
            f"{reverse('login')}?next=/explorer/",
            {'username': 'analyst', 'password': 'safe-password', 'next': '/explorer/'},
        )
        self.assertRedirects(response, '/explorer/', fetch_redirect_response=False)

    def test_login_ignores_external_next_url(self):
        response = self.client.post(
            reverse('login'),
            {'username': 'analyst', 'password': 'safe-password', 'next': 'https://example.com'},
        )
        self.assertRedirects(response, '/', fetch_redirect_response=False)

    def test_staff_can_open_admin_panel(self):
        staff = User.objects.create_user(
            username='admin-panel', password='safe-password', is_staff=True,
            is_superuser=True,
        )
        self.client.force_login(staff)
        response = self.client.get('/admin/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Administration dashboard')
        self.assertContains(response, 'Administrator access only')
        self.assertContains(response, 'admin-sidebar-brand')
        self.assertContains(response, 'admin-sidebar-user')
        self.assertContains(response, 'admin-sidebar-signout')
        self.assertContains(response, 'WORKSPACE')
        self.assertContains(response, 'id="nav-sidebar"')
        self.assertContains(response, 'admin-modern.css?v=7')

    def test_staff_cannot_open_user_panel(self):
        staff = User.objects.create_user(
            username='isolated-admin', password='safe-password', is_staff=True
        )
        self.client.force_login(staff)
        response = self.client.get(reverse('dashboard'))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], '/access-denied/')

    def test_normal_user_cannot_open_admin_panel(self):
        self.client.login(username='analyst', password='safe-password')
        response = self.client.get('/admin/')
        self.assertEqual(response.status_code, 302)
        self.assertIn('/admin/login/', response['Location'])

    def test_password_change_requires_login(self):
        response = self.client.get(reverse('password_change'))
        self.assertEqual(response.status_code, 302)
        self.assertIn('/login/', response['Location'])

    def test_admin_dashboard_shows_live_summary(self):
        staff = User.objects.create_user(
            username='summary-admin', password='safe-password', is_staff=True
        )
        self.client.force_login(staff)
        response = self.client.get('/admin/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Matches')
        self.assertContains(response, 'QUICK ACTIONS')

    def test_admin_crud_pages_render(self):
        staff = User.objects.create_user(
            username='crud-admin', password='safe-password', is_staff=True,
            is_superuser=True
        )
        self.client.force_login(staff)
        list_response = self.client.get('/admin/analytics/team/')
        add_response = self.client.get('/admin/analytics/team/add/')
        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(add_response.status_code, 200)
        self.assertContains(list_response, 'DATA MANAGEMENT')
        self.assertContains(add_response, 'RECORD MANAGEMENT')
