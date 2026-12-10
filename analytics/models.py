from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models


class Team(models.Model):
    name = models.CharField(max_length=120, unique=True)
    short_name = models.CharField(max_length=20, blank=True)

    def __str__(self):
        return self.name


class Player(models.Model):
    name = models.CharField(max_length=120, unique=True)
    team = models.ForeignKey(Team, null=True, blank=True, on_delete=models.SET_NULL)

    def __str__(self):
        return self.name


class Venue(models.Model):
    name = models.CharField(max_length=200, unique=True)
    city = models.CharField(max_length=100, blank=True)

    def __str__(self):
        return self.name


class Season(models.Model):
    year = models.PositiveIntegerField(unique=True, db_index=True)

    def __str__(self):
        return str(self.year)


class Match(models.Model):
    external_id = models.CharField(max_length=100, unique=True)
    season = models.ForeignKey(Season, on_delete=models.PROTECT, related_name='matches')
    date = models.DateField(null=True, blank=True)
    venue = models.ForeignKey(Venue, null=True, blank=True, on_delete=models.SET_NULL)
    team1 = models.ForeignKey(Team, on_delete=models.PROTECT, related_name='matches_as_team1')
    team2 = models.ForeignKey(Team, on_delete=models.PROTECT, related_name='matches_as_team2')
    toss_winner = models.ForeignKey(Team, null=True, blank=True, on_delete=models.SET_NULL, related_name='tosses_won')
    toss_decision = models.CharField(max_length=20, blank=True)
    winner = models.ForeignKey(Team, null=True, blank=True, on_delete=models.SET_NULL, related_name='wins')
    player_of_match = models.ForeignKey(Player, null=True, blank=True, on_delete=models.SET_NULL)
    result = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=['season', 'date']), models.Index(fields=['winner'])]

    def __str__(self):
        return f'{self.team1} vs {self.team2} ({self.season})'


class Delivery(models.Model):
    match = models.ForeignKey(Match, on_delete=models.CASCADE, related_name='deliveries')
    innings = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    over = models.PositiveSmallIntegerField()
    ball = models.PositiveSmallIntegerField()
    batter = models.ForeignKey(Player, on_delete=models.PROTECT, related_name='balls_faced')
    bowler = models.ForeignKey(Player, on_delete=models.PROTECT, related_name='balls_bowled')
    batting_team = models.ForeignKey(Team, on_delete=models.PROTECT, related_name='deliveries_batted')
    batsman_runs = models.PositiveSmallIntegerField(default=0)
    extra_runs = models.PositiveSmallIntegerField(default=0)
    total_runs = models.PositiveSmallIntegerField(default=0)
    is_wicket = models.BooleanField(default=False)


class DatasetImport(models.Model):
    STATUS_CHOICES = [('pending', 'Pending'), ('success', 'Success'), ('failed', 'Failed')]
    file_name = models.CharField(max_length=255)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    rows_processed = models.PositiveIntegerField(default=0)
    rows_rejected = models.PositiveIntegerField(default=0)
    message = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)


class PredictionRecord(models.Model):
    TYPE_CHOICES = [('score', 'First innings score'), ('outcome', 'Match outcome')]
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    prediction_type = models.CharField(max_length=20, choices=TYPE_CHOICES)
    inputs = models.JSONField(default=dict)
    result = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
