"""Fill the database with demo circles, hosts, students, events and Kringpunten check-ins.

    python manage.py seed_events

Safe to run more than once: everything is matched on username/title/short name,
and event dates are always set relative to today so they stay "upcoming".
Demo accounts get the password from --password (default: vubevents-demo).
"""
import random
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import Circle, OrganisationApplication, User
from events.models import Attendance, Event
from league.models import CheckIn
from league.services import calculate_points

CIRCLES = [
    # short name, full name, colour
    ("WK", "Wetenschappelijke Kring", "#0c8599"),
    ("PK", "Polytechnische Kring", "#e8590c"),
    ("TK", "TK VUB", "#7048e8"),
]

HOSTS = [
    # username, display name, circle, bio
    ("wk_vub", "Wetenschappelijke Kring", "WK", "Student circle for the science students at VUB."),
    ("pk_vub", "Polytechnische Kring", "PK", "Student circle for the engineering students at VUB."),
    ("tk_vub", "TK VUB", "TK", "Student circle at VUB."),
    ("vub_sport", "VUB Sport", None, "Sports activities on and around campus."),
]

# Demo students (username, circle) so the leaderboard isn't empty.
STUDENTS = [
    ("lotte", "WK"), ("arne", "WK"), ("yasmina", "WK"), ("jonas", "WK"),
    ("elias", "PK"), ("noor", "PK"), ("victor", "PK"), ("fien", "PK"), ("milan", "PK"),
    ("sara", "TK"), ("ruben", "TK"), ("ines", "TK"),
    ("demo_student", None),
]

# host, title, category, days from today, start hour, duration (h), venue, address, lat, lng, price, capacity, description
EVENTS = [
    ("wk_vub", "Openingscantus WK", "cantus", 3, 20, 5, "Kultuurkaffee", "Pleinlaan 2, 1050 Elsene",
     50.8225, 4.3955, 8, 150, "Kick off the semester the traditional way: songs, codex and a lot of beer. Bring your codex!"),
    ("pk_vub", "PK TD: Neon Night", "td", 5, 22, 6, "Fuse", "Blaesstraat 208, 1000 Brussel",
     50.8355, 4.3450, 6, 600, "The biggest TD of the semester. Neon dress code, glow sticks at the door."),
    ("tk_vub", "TK Quiz Night", "culture", 7, 20, 3, "Gebouw D, VUB campus", "Pleinlaan 2, 1050 Elsene",
     50.8232, 4.3962, 2, 80, "Teams of 4–6, ten rounds, one legendary trophy. Register your team in the comments."),
    ("vub_sport", "Ter Kamerenbos Morning Run", "sport", 4, 9, 1, "Ter Kamerenbos", "Ter Kamerenbos, 1000 Brussel",
     50.8105, 4.3790, 0, None, "Easy 5 km social run around the lake. All levels welcome, coffee afterwards."),
    ("wk_vub", "Lecture: Black Holes Explained", "talk", 9, 18, 2, "Aula Q, VUB campus", "Pleinlaan 2, 1050 Elsene",
     50.8216, 4.3925, 0, 200, "An astrophysicist explains what we actually know about black holes. Q&A + drinks afterwards."),
    ("pk_vub", "3D Printing Workshop", "workshop", 11, 14, 3, "FabLab Brussels", "Pleinlaan 9, 1050 Elsene",
     50.8212, 4.3946, 5, 20, "Design and print your own keychain. Laptops recommended, filament provided."),
    ("tk_vub", "Pubcrawl Elsene", "td", 12, 20, 5, "Flagey", "Heilig-Kruisplein, 1050 Elsene",
     50.8275, 4.3721, 10, 120, "Six bars, one t-shirt, zero regrets. Meeting point in front of Flagey."),
    ("wk_vub", "Kerstcantus", "cantus", 16, 20, 5, "Kultuurkaffee", "Pleinlaan 2, 1050 Elsene",
     50.8225, 4.3955, 8, 150, "Last cantus before the exams, in Christmas sweaters."),
    ("vub_sport", "Winter Wonders Ice Skating", "sport", 14, 19, 2, "Winterpret, De Brouckèreplein", "De Brouckèreplein, 1000 Brussel",
     50.8507, 4.3523, 7, 40, "Group ice skating at the Christmas market. Skates included in the price."),
    ("pk_vub", "Galabal Polytechnica", "gala", 60, 21, 6, "Square Brussels Meeting Centre", "Kunstberg, 1000 Brussel",
     50.8437, 4.3560, 45, 900, "Black tie, live band, dinner and a dance floor until late. Tickets include dinner."),
    ("tk_vub", "Study Session: Blok Together", "other", 20, 10, 8, "VUB Library", "Pleinlaan 2, 1050 Elsene",
     50.8221, 4.3938, 0, 60, "Study together during the exam period. Free coffee every two hours, pomodoro timer on the big screen."),
    ("wk_vub", "Atomium Night Visit", "culture", 25, 19, 3, "Atomium", "Atomiumplein 1, 1020 Brussel",
     50.8949, 4.3415, 12, 50, "Exclusive evening visit to the Atomium with a guided tour and view over Brussels."),
    ("vub_sport", "5-a-side Football Tournament", "sport", 8, 13, 5, "VUB Sporthal", "Pleinlaan 2, 1050 Elsene",
     50.8197, 4.3990, 3, 96, "Circle vs circle football tournament. Teams of 5 + 2 subs. Winner gets a barrel."),
    ("pk_vub", "Delirium Beer Tasting", "culture", 18, 19, 3, "Delirium Café", "Getrouwheidsgang 4, 1000 Brussel",
     50.8481, 4.3537, 15, 30, "Guided tasting of six Belgian beers, with snacks."),
    ("wk_vub", "Jette Campus Welcome Drink", "td", 6, 17, 4, "Brussels Health Campus", "Laarbeeklaan 103, 1090 Jette",
     50.8866, 4.3080, 0, None, "Free welcome drink for everyone on the Jette campus."),
]

# Events earlier this semester: the demo students checked in at these.
PAST_EVENTS = [
    ("wk_vub", "WK Doop", "cantus", -40, 20, 5, "Kultuurkaffee", "Pleinlaan 2, 1050 Elsene",
     50.8225, 4.3955, 5, 120, "The yearly baptism of the new WK members."),
    ("pk_vub", "PK Halloween TD", "td", -30, 22, 6, "Fuse", "Blaesstraat 208, 1000 Brussel",
     50.8355, 4.3450, 6, 600, "Costume party. Best costume wins a crate."),
    ("tk_vub", "TK Spaghetti-avond", "other", -20, 18, 4, "Gebouw D, VUB campus", "Pleinlaan 2, 1050 Elsene",
     50.8232, 4.3962, 5, 100, "All-you-can-eat spaghetti to fund the TK weekend."),
    ("vub_sport", "Circle Relay Run", "sport", -15, 14, 3, "Jubelpark", "Jubelpark, 1000 Brussel",
     50.8404, 4.3930, 0, None, "Relay race between the circles around the Jubelpark."),
    ("wk_vub", "Jette Lab Tour", "talk", -12, 15, 2, "Brussels Health Campus", "Laarbeeklaan 103, 1090 Jette",
     50.8866, 4.3080, 0, 40, "Guided tour through the research labs on the Jette campus."),
    ("pk_vub", "PK Cantus", "cantus", -8, 20, 5, "Kultuurkaffee", "Pleinlaan 2, 1050 Elsene",
     50.8225, 4.3955, 8, 150, "Engineering-themed cantus."),
    ("tk_vub", "TK Karaoke Night", "culture", -5, 21, 4, "Flagey", "Heilig-Kruisplein, 1050 Elsene",
     50.8275, 4.3721, 3, 80, "Sing your heart out at the karaoke bar near Flagey."),
    ("vub_sport", "Ter Kamerenbos Bootcamp", "sport", -3, 10, 2, "Ter Kamerenbos", "Ter Kamerenbos, 1000 Brussel",
     50.8105, 4.3790, 0, 30, "Outdoor bootcamp session in the park."),
]

# Happening right now, so you can try checking in straight away.
LIVE_EVENT = ("tk_vub", "TK Board Game Café", "culture", "Gebouw D, VUB campus", "Pleinlaan 2, 1050 Elsene",
              50.8232, 4.3962, 0, 60, "Drop in for board games, snacks and good company. Check in with the code on the screen!")

OUTDOOR = {
    "Ter Kamerenbos Morning Run", "Pubcrawl Elsene", "Winter Wonders Ice Skating",
    "Circle Relay Run", "Ter Kamerenbos Bootcamp",
}


class Command(BaseCommand):
    help = "Create demo circles, hosts, students, events and check-ins."

    def add_arguments(self, parser):
        parser.add_argument("--password", default="vubevents-demo", help="Password for the demo accounts.")

    @transaction.atomic
    def handle(self, *args, **options):
        password = options["password"]
        circles = {}
        for short, name, color in CIRCLES:
            circles[short], _ = Circle.objects.update_or_create(
                short_name=short, defaults={"name": name, "color": color},
            )

        hosts = {}
        for username, name, circle, bio in HOSTS:
            hosts[username] = self._user(
                username, password,
                first_name=name, bio=bio, account_type=User.AccountType.HOST,
                email_verified=True, circle=circles.get(circle),
            )
            # Demo hosts are organisations that a site owner already approved
            OrganisationApplication.objects.update_or_create(
                user=hosts[username],
                defaults={
                    "kind": OrganisationApplication.Kind.CIRCLE if circle else OrganisationApplication.Kind.OTHER,
                    "official_channels": "Demo account",
                    "contact_person": name,
                    "status": OrganisationApplication.Status.APPROVED,
                },
            )

        today = timezone.localdate()
        tz = timezone.get_current_timezone()

        def save_event(host, title, category, starts_at, duration, venue, address, lat, lng, price, capacity, description):
            event, _ = Event.objects.update_or_create(
                title=title, host=hosts[host],
                defaults={
                    "category": category, "description": description,
                    "starts_at": starts_at, "ends_at": starts_at + timedelta(hours=duration),
                    "location_name": venue, "address": address,
                    "latitude": Decimal(str(lat)), "longitude": Decimal(str(lng)),
                    "price": Decimal(price), "capacity": capacity, "is_outdoor": title in OUTDOOR,
                },
            )
            return event

        for host, title, category, days, hour, duration, *rest in EVENTS + PAST_EVENTS:
            starts_at = timezone.make_aware(datetime.combine(today + timedelta(days=days), time(hour)), tz)
            save_event(host, title, category, starts_at, duration, *rest)

        host, title, category, *rest = LIVE_EVENT
        live_start = timezone.localtime().replace(minute=0, second=0, microsecond=0) - timedelta(hours=1)
        live = save_event(host, title, category, live_start, 5, *rest)

        # Demo students + their check-ins at past events (fixed random seed → same result every run)
        rng = random.Random(42)
        past = list(Event.objects.filter(title__in=[e[1] for e in PAST_EVENTS]).select_related("host"))
        created = 0
        for username, circle in STUDENTS:
            student = self._user(username, password, email=f"{username}@example.com", circle=circles.get(circle))
            if username == "demo_student":
                continue
            for event in rng.sample(past, rng.randint(2, len(past))):
                if CheckIn.objects.filter(user=student, event=event).exists():
                    continue
                CheckIn.objects.create(
                    user=student, event=event, circle=student.circle, points=calculate_points(student, event),
                )
                Attendance.objects.get_or_create(user=student, event=event)
                created += 1

        self.stdout.write(self.style.SUCCESS(
            f"Seeded {len(circles)} circles, {len(hosts)} hosts, {len(STUDENTS)} students, "
            f"{len(EVENTS) + len(PAST_EVENTS) + 1} events and {created} new check-ins.\n"
            f"Demo password for every demo account: {password}\n"
            f"Live event '{live.title}' check-in code: {live.checkin_code}"
        ))

    @staticmethod
    def _user(username, password, **fields):
        user, created = User.objects.get_or_create(username=username, defaults=fields)
        if created:
            user.set_password(password)
            user.save()
        elif fields.get("circle") and not user.circle_id:
            user.circle = fields["circle"]
            user.save(update_fields=["circle"])
        return user
