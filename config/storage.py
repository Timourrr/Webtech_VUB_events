"""Static files get ?v=<time of the last change> behind their URL (base.css?v=1796833462).

Browsers keep CSS/JS in their cache, so after a change they could keep showing the old
version (new HTML with old CSS = broken layout). A changed file gets a new URL, so the
browser loads the new copy right away. No need to bump a version by hand.
"""
import os

from django.contrib.staticfiles import finders
from django.contrib.staticfiles.storage import StaticFilesStorage


class VersionedStaticFilesStorage(StaticFilesStorage):
    def url(self, name):
        url = super().url(name)
        path = finders.find(name)  # the file in an app's static/ folder or in STATICFILES_DIRS
        if isinstance(path, str) and os.path.exists(path):
            return f"{url}?v={int(os.path.getmtime(path))}"
        return url
