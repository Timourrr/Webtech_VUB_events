"""Fill the database with demo circles, hosts, students, events, Kringpunten check-ins,
friends and follows for demo_student, a friend group (FRIEND_GROUP) with comments and replies,
the verified host Infogroep with its own events, and a site owner (ADMINS) for /admin/.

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
from events.models import Attendance, Comment, Event
from league.models import CheckIn
from league.services import calculate_points
from social.models import Follow, Friendship
from social.services import friendship_between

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

# Demo organisations that still wait for a site owner's review (Review page, "Waiting for review" tab).
# username, display name, bio
PENDING_HOSTS = [
    ("ascom_vub", "ASCOM", "African Student Community at the VUB."),
]

# Site owners (staff + superuser): they review organisations and can use /admin/. Demo password, fake email.
ADMINS = ["Happy"]

# A verified organisation with its own password, its own events, and followers from the friend group
# username, password, display name, bio
INFOGROEP = ("Infogroep", "Infogroep", "Infogroep",
             "Informatica Groep: the student circle for the computer science students at the VUB.")
# follower → the Infogroep event they go to
INFOGROEP_FOLLOWERS = {
    "Yanis": "Infogroep Hackathon",
    "Ahmed": "Git & GitHub Workshop",
    "Feras": "Infogroep LAN Party",
}
# Same columns as EVENTS. Kept apart from EVENTS, so the friend group's events don't shift.
INFOGROEP_EVENTS = [
    ("Infogroep", "Infogroep Pizza & Code Night", "other", 0, 20, 3, "Gebouw F, VUB campus", "Pleinlaan 2, 1050 Elsene",
     50.8236, 4.3925, 0, 50, "Pizza, laptops and side projects: show what you're building or get help with your own code."),
    ("Infogroep", "Git & GitHub Workshop", "workshop", 6, 18, 2, "Gebouw F, VUB campus", "Pleinlaan 2, 1050 Elsene",
     50.8236, 4.3925, 0, 40, "Branches, pull requests and merge conflicts, hands-on. Bring a laptop with Git installed."),
    ("Infogroep", "Infogroep Hackathon", "workshop", 10, 10, 24, "Gebouw F, VUB campus", "Pleinlaan 2, 1050 Elsene",
     50.8236, 4.3925, 0, 80, "24 hours of coding in teams of up to 4. Pizza at midnight, prizes for the three best projects."),
    ("Infogroep", "Infogroep LAN Party", "other", 13, 19, 6, "Gebouw D, VUB campus", "Pleinlaan 2, 1050 Elsene",
     50.8232, 4.3962, 3, 60, "Bring your own computer: game tournaments, snacks and drinks until late."),
    ("Infogroep", "Infogroep Cantus", "cantus", 21, 20, 5, "Kultuurkaffee", "Pleinlaan 2, 1050 Elsene",
     50.8225, 4.3955, 8, 150, "The cantus of the computer science students. Bring your codex!"),
]

# Demo students (username, circle) so the leaderboard isn't empty.
STUDENTS = [
    ("lotte", "WK"), ("arne", "WK"), ("yasmina", "WK"), ("jonas", "WK"),
    ("elias", "PK"), ("noor", "PK"), ("victor", "PK"), ("fien", "PK"), ("milan", "PK"),
    ("sara", "TK"), ("ruben", "TK"), ("ines", "TK"),
    ("demo_student", None),
]

# A group of 6 friends (password = username). They're all friends with each other, each follows
# 2 hosts, goes to 3 events, posted 3 comments and replied to 3 comments of the others.
FRIEND_GROUP = ["Yanis", "Ahmed", "Joachim", "Mitri", "Feras", "Armel"]
FOLLOWABLE_HOSTS = ["wk_vub", "pk_vub", "tk_vub", "vub_sport"]
# (comment, the reply someone else in the group gives); 3 per member, in FRIEND_GROUP order
GROUP_CONVERSATIONS = [
    ("Who else is going? Let's meet at the entrance 15 minutes before.", "Count me in, see you at the entrance!"),
    ("Is there a cloakroom?", "Last time there was one, €1 per jacket."),
    ("Can't wait for this one!", "Same here, it's going to be great."),
    ("Do we need tickets in advance or can we pay at the door?", "You can pay at the door, but come early."),
    ("Iemand die mee wil fietsen vanaf campus Etterbeek?", "Ik fiets mee! Om 19u aan de ingang van gebouw D?"),
    ("Last year's edition was amazing, don't miss it.", "Agreed, I'm bringing my roommates this time."),
    ("Is it okay to come a bit later?", "Sure, I'm only arriving after my lab anyway."),
    ("Wat is de dresscode?", "Gewoon casual denk ik, niets speciaals."),
    ("Bringing two friends from my class, hope that's fine!", "The more the merrier!"),
    ("Is there food or should we eat before?", "Eat before to be safe, there are only snacks."),
    ("First time going, any tips?", "Wear comfortable shoes and bring some water."),
    ("Wie gaat er mee na de les van 18u?", "Ik! We kunnen samen vertrekken."),
    ("Can we pay by card there?", "Yes, card and Payconiq both worked last time."),
    ("Super excited, see you all there 🎉", "See you there! 🙌"),
    ("Is there a group chat for this?", "I'll make one and add everyone who's going."),
    ("How long does it usually last?", "About three hours, but people often stay longer."),
    ("Saving a spot for anyone who arrives late!", "Thanks, I'll text you when I'm there."),
    ("Does anyone have a spare ticket?", "Ask in the group chat, someone might sell one."),
]

# demo_student's social life: friends, someone who sent a request, and followed hosts
DEMO_FRIENDS = ["lotte", "arne", "noor"]
DEMO_FRIEND_REQUEST = "sara"
DEMO_FOLLOWS = ["wk_vub", "pk_vub"]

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

        for username, name, bio in PENDING_HOSTS:
            host = self._user(
                username, password,
                first_name=name, bio=bio, email=f"{username}@example.com",
                account_type=User.AccountType.HOST, email_verified=True,
            )
            # get_or_create: running the seed again never undoes a site owner's decision
            OrganisationApplication.objects.get_or_create(
                user=host,
                defaults={
                    "kind": OrganisationApplication.Kind.STUDENT_GROUP,
                    "official_channels": "Demo account: look up the official channels of the group yourself.",
                    "contact_person": f"Demo contact for {name}",
                },
            )

        for username in ADMINS:
            self._user(
                username, password,
                email=f"{username.lower()}@example.com", is_staff=True, is_superuser=True,
            )

        username, own_password, name, bio = INFOGROEP
        hosts[username] = self._user(
            username, own_password,
            first_name=name, bio=bio, email=f"{username.lower()}@example.com",
            account_type=User.AccountType.HOST, email_verified=True,
        )
        OrganisationApplication.objects.update_or_create(
            user=hosts[username],
            defaults={
                "kind": OrganisationApplication.Kind.CIRCLE,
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

        for host, title, category, days, hour, duration, *rest in EVENTS + PAST_EVENTS + INFOGROEP_EVENTS:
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

        # demo_student's friends, a friend request and followed hosts, so "My connections" isn't empty
        demo = User.objects.get(username="demo_student")
        friends = [User.objects.get(username=name) for name in DEMO_FRIENDS]
        for friend in friends:
            if friendship_between(demo, friend) is None:
                Friendship.objects.create(
                    from_user=demo, to_user=friend,
                    status=Friendship.Status.ACCEPTED, accepted_at=timezone.now(),
                )
        requester = User.objects.get(username=DEMO_FRIEND_REQUEST)
        if friendship_between(demo, requester) is None:
            Friendship.objects.create(from_user=requester, to_user=demo)
        for username in DEMO_FOLLOWS:
            Follow.objects.get_or_create(follower=demo, host=hosts[username])
        # Friends say "I'm going" to the first upcoming events (1, 2 or 3 friends per event)
        upcoming = Event.objects.filter(title__in=[e[1] for e in EVENTS]).order_by("starts_at")[:4]
        for i, event in enumerate(upcoming):
            for friend in friends[: i % len(friends) + 1]:
                Attendance.objects.get_or_create(user=friend, event=event)

        self._seed_friend_group(hosts)

        # Part of the friend group follows Infogroep, and each goes to one of its events
        infogroep = hosts[INFOGROEP[0]]
        for username, title in INFOGROEP_FOLLOWERS.items():
            member = User.objects.get(username=username)
            Follow.objects.get_or_create(follower=member, host=infogroep)
            Attendance.objects.get_or_create(user=member, event=Event.objects.get(title=title, host=infogroep))

        self.stdout.write(self.style.SUCCESS(
            f"Seeded {len(ADMINS)} admin(s), {len(circles)} circles, {len(hosts)} hosts (+{len(PENDING_HOSTS)} waiting for review), "
            f"{len(STUDENTS)} students (+{len(FRIEND_GROUP)} in the friend group), "
            f"{len(EVENTS) + len(PAST_EVENTS) + len(INFOGROEP_EVENTS) + 1} events and {created} new check-ins.\n"
            f"Demo password for every demo account: {password} "
            f"(the friend group {', '.join(FRIEND_GROUP)} uses the username as password, "
            f"{INFOGROEP[0]} has its own password, see INFOGROEP)\n"
            f"Live event '{live.title}' check-in code: {live.checkin_code}"
        ))

    def _seed_friend_group(self, hosts):
        """FRIEND_GROUP: all friends with each other, 2 followed hosts, 3 events, 3 comments and 3 replies each."""
        members = [self._user(name, name, email=f"{name.lower()}@example.com") for name in FRIEND_GROUP]

        for i, member in enumerate(members):
            for other in members[i + 1:]:
                if friendship_between(member, other) is None:
                    Friendship.objects.create(
                        from_user=member, to_user=other,
                        status=Friendship.Status.ACCEPTED, accepted_at=timezone.now(),
                    )

        upcoming = list(Event.objects.filter(title__in=[e[1] for e in EVENTS]).order_by("starts_at"))
        comments = []
        for i, member in enumerate(members):
            for k in range(2):
                Follow.objects.get_or_create(
                    follower=member, host=hosts[FOLLOWABLE_HOSTS[(i + k) % len(FOLLOWABLE_HOSTS)]],
                )
            # Neighbours in the list share an event, so "Friends going" has something to show
            events = [upcoming[(2 * i + k) % len(upcoming)] for k in range(3)]
            for k, event in enumerate(events):
                Attendance.objects.get_or_create(user=member, event=event)
                text, _ = GROUP_CONVERSATIONS[3 * i + k]
                comment, _ = Comment.objects.get_or_create(event=event, author=member, parent=None, body=text)
                comments.append(comment)

        # Comment number c (by member c // 3) gets its reply from one of the next 3 members,
        # so every member replies to exactly 3 comments of the others
        for c, comment in enumerate(comments):
            author, k = divmod(c, 3)
            replier = members[(author + k + 1) % len(members)]
            _, reply = GROUP_CONVERSATIONS[c]
            Comment.objects.get_or_create(event=comment.event, author=replier, parent=comment, body=reply)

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
