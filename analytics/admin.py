from django.contrib import admin
from .models import Team, Player, Venue, Season, Match, Delivery, DatasetImport, PredictionRecord

admin.site.site_header = 'IPL Insights Administration'
admin.site.site_title = 'IPL Insights Admin'
admin.site.index_title = 'System management'



@admin.register(Team)
class TeamAdmin(admin.ModelAdmin):
    list_display = ('name', 'short_name')
    search_fields = ('name', 'short_name')


@admin.register(Player)
class PlayerAdmin(admin.ModelAdmin):
    list_display = ('name', 'team')
    list_filter = ('team',)
    search_fields = ('name',)


@admin.register(Venue)
class VenueAdmin(admin.ModelAdmin):
    list_display = ('name', 'city')
    search_fields = ('name', 'city')


@admin.register(Season)
class SeasonAdmin(admin.ModelAdmin):
    list_display = ('year',)
    ordering = ('-year',)


@admin.register(Match)
class MatchAdmin(admin.ModelAdmin):
    list_display = ('external_id', 'season', 'date', 'team1', 'team2', 'winner', 'venue')
    list_filter = ('season', 'venue', 'winner')
    search_fields = ('external_id', 'team1__name', 'team2__name')
    autocomplete_fields = ('team1', 'team2', 'winner', 'venue', 'toss_winner', 'player_of_match')
    date_hierarchy = 'date'


@admin.register(Delivery)
class DeliveryAdmin(admin.ModelAdmin):
    list_display = ('match', 'innings', 'over', 'ball', 'batter', 'bowler', 'total_runs', 'is_wicket')
    list_filter = ('innings', 'is_wicket', 'batting_team')
    search_fields = ('match__external_id', 'batter__name', 'bowler__name')
    autocomplete_fields = ('match', 'batter', 'bowler', 'batting_team')


@admin.register(DatasetImport)
class DatasetImportAdmin(admin.ModelAdmin):
    list_display = ('file_name', 'status', 'rows_processed', 'rows_rejected', 'created_by', 'created_at')
    list_filter = ('status', 'created_at')
    search_fields = ('file_name', 'message')
    readonly_fields = ('created_at',)


@admin.register(PredictionRecord)
class PredictionRecordAdmin(admin.ModelAdmin):
    list_display = ('user', 'prediction_type', 'created_at')
    list_filter = ('prediction_type', 'created_at')
    search_fields = ('user__username',)
    readonly_fields = ('user', 'prediction_type', 'inputs', 'result', 'created_at')
