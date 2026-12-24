import time

from django import forms

MAX_FORECAST_DAYS = 14


class PlanForm(forms.Form):
    origin_lat = forms.FloatField(min_value=-90, max_value=90)
    origin_lon = forms.FloatField(min_value=-180, max_value=180)
    dest_lat = forms.FloatField(min_value=-90, max_value=90)
    dest_lon = forms.FloatField(min_value=-180, max_value=180)
    departure = forms.DateTimeField()
    load_lb = forms.IntegerField(min_value=0, max_value=100_000)
    interval = forms.TypedChoiceField(choices=[(10, 10), (25, 25), (50, 50)], coerce=int)

    def clean_departure(self):
        value = self.cleaned_data["departure"]
        ts = value.timestamp()
        if ts < time.time() - 3600:
            raise forms.ValidationError("Departure is in the past.")
        if ts > time.time() + MAX_FORECAST_DAYS * 86400:
            raise forms.ValidationError(
                f"Forecasts only reach about {MAX_FORECAST_DAYS} days ahead."
            )
        return int(ts)
