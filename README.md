# VUB Events

A Web application for discovering, creating and sharing events at and around VUB.
Group project for the course **Web Technologies** (VUB, 2026–2027).

## Team

| Name | GitHub |
|------|--------|
| Timour Theunissen | [@Timourrr](https://github.com/Timourrr) |
| Yeno Ghijselings | @yenogh |
| Happy De-Benoit Bikorimana | @happybikorimana |
| Helena Hedbrant | @Lingonnet |

## Tech stack

- **Backend:** Django (Python)
- **Database:** PostgreSQL
- **Map:** Leaflet + OpenStreetMap
- **Styling:** CSS
- **Weather:** [Open-Meteo](https://open-meteo.com/) REST API (free, no API key)
- **Routes:** [OSRM](https://project-osrm.org/) on `routing.openstreetmap.de` + [Nominatim](https://nominatim.org/) address search (free, no API key)

## Requirements

- Python **3.12+**
- Git
- Docker Desktop (runs the PostgreSQL database)

## Setup

### 1. Clone the repository
If you have ssh setup:
```bash
git clone git@github.com:Timourrr/Webtech_VUB_events.git
cd Webtech_VUB_events
```
If not:
```bash
git clone https://github.com/Timourrr/Webtech_VUB_events.git
cd Webtech_VUB_events
```

### 2. Create and activate a virtual environment

macOS / Linux:
```bash
python3 -m venv venv
source venv/bin/activate
```



Windows:
```bash
python -m venv venv
venv\Scripts\activate
```
If you are using powershell on windows
```bash
python -m venv venv
venv\Scripts\Activate.ps1
```

Your prompt should now start with `(venv)`.
Use AI if you get errors they are good at solving them
### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Create your .env file

The `.env` file holds your local settings and passwords. It is ignored by Git, so never commit it.

macOS / Linux:
```bash
cp .env.example .env
```

Windows:
```bash
copy .env.example .env
```

### 5. Start the database

Make sure Docker Desktop is running, then:
```bash
docker compose up -d --wait
```
If this fails because port 5432 is in use, stop any other PostgreSQL running on your computer.

### 6. Apply migrations

```bash
python manage.py migrate
```

Optionally fill the database with demo circles, hosts, students, events and Kringpunten check-ins:

```bash
python manage.py seed_events
```

All demo accounts get the password `vubevents-demo` (change it with `--password`):
hosts `wk_vub`, `pk_vub`, `tk_vub`, `vub_sport`, students such as `lotte`, `elias`, `sara` and `demo_student`,
and the site owner `Happy` (staff + superuser, for `/admin/` and the Review page).
The friend group `Yanis`, `Ahmed`, `Joachim`, `Mitri`, `Feras`, `Armel` uses the username as password, and the host `Infogroep` has the password `Infogroep`.
Running it again is safe: it updates the events and moves their dates forward.
It also creates an event that is happening *right now* and prints its check-in code, so you can try Kringpunten.

### 7. Run the development server

```bash
python manage.py runserver
```

Open <http://127.0.0.1:8000>.

Stop the server with `Ctrl+C` and leave the virtual environment with `deactivate`.
Stop the database with `docker compose stop`. Your data is kept for next time.

## Accounts and verification

| Account | Email | Check | Active |
|---|---|---|---|
| Student | any address | none; confirming a `@vub.be` address gives the ✔ VUB badge | right away |
| Host, individual | must be `@vub.be` | confirmation link | after the link |
| Host, organisation (circle, student group, other) | any address | confirmation link + review by a site owner through an official channel | after the link and the approval |

"Active" means joining events, commenting and checking in. Active hosts can also create events.

- **Emails are printed in the terminal** where `runserver` runs, so you can click the links locally.
  To send real emails later, set `EMAIL_URL` in `.env` (see `.env.example`).
- **Site owners** review organisations on <http://127.0.0.1:8000/accounts/review/>.
  Make yourself one with `python manage.py createsuperuser` (give it an email address to get the review emails).
- No ID documents are stored.

## Friends, following and comments

- **Students add each other as friends:** one sends a request, the other accepts it.
  Hosts can't have friends; students **follow** them instead.
- **Public pages** (`/users/<username>/`): everyone sees a student's number of friends.
  Only their friends also see their other friends and the events they're going to.
  A host's page always shows the events it organises.
- **My connections** (`/connections/`, in the menu for students): friend requests, a search box to find people,
  and two tabs: events your friends go to, and events by the hosts you follow.
- **Event pages** show how many of your friends are going (click to see who). Event cards show the number with a 👤 icon.
- **Comments** can get replies. Replies stay one level deep: answering a reply adds it to the same thread.
- `python manage.py seed_events` gives `demo_student` 3 friends, 1 open friend request and 2 followed hosts.

## Routes to an event

Every event page has a **Route to this event** card under the map: you never leave the site.

- Choose how you travel (walk, bike, car) and where you start: your location, VUB Etterbeek, VUB Jette or a typed address.
- The route is drawn in the map with the distance, the travel time and turn-by-turn steps (click a step to zoom to it).
- Django calls the free services, not the browser (`events/routing.py`, endpoints `/api/events/<id>/route/` and `/api/geocode/`):
  - [OSRM](https://project-osrm.org/) on `routing.openstreetmap.de` (FOSSGIS), the same router openstreetmap.org uses;
  - [Nominatim](https://nominatim.org/) turns an address into coordinates.
- Both are free and fair-use: results are cached, every call says who we are (User-Agent),
  and addresses are only looked up when you press **Find** (max 1 per second, no search-as-you-type).
- Public transport isn't included: there's no free public transport routing service without an API key.

## Public API (export of our data)

Everything users create on the site that isn't private is published as JSON, so other sites and apps can use it.
No login or API key needed, only `GET`, and every endpoint sends `Access-Control-Allow-Origin: *`
so it can also be called from JavaScript on another website.
Private data (friends, who follows whom, email addresses) is never exported.

| Endpoint | What you get |
|---|---|
| `GET /api/events/` | Upcoming events, with the same filters as the Discover page |
| `GET /api/events/<id>/` | One event, with its comments and their replies |
| `GET /api/events/<id>/comments/` | Only the comments of one event, with their replies |
| `GET /api/kringpunten/` | The Kringpunten league: circles, top students and venues |

The code is in `events/views.py` (`api_events`, `api_event_detail`, `api_event_comments`) and `league/views.py` (`api_league`).

### `GET /api/events/`

Filters (all optional, combine them as you like):

| Parameter | Example | Meaning |
|---|---|---|
| `q` | `?q=cantus` | Words in the title, venue or host name |
| `category` | `?category=sport` | `cantus`, `td`, `sport`, `culture`, `talk`, `workshop`, `gala` or `other` |
| `date_from`, `date_to` | `?date_from=2026-12-01&date_to=2026-12-31` | Only events in this period (YYYY-MM-DD) |
| `free` | `?free=on` | Only free events |
| `past` | `?past=on` | Also events that already happened |

Answer: `{"count": 2, "results": [ ...events... ]}`. Every event has these fields:

| Field | Type | Meaning |
|---|---|---|
| `id` | number | Id of the event (use it in the other endpoints) |
| `title`, `description` | text | |
| `category`, `category_label` | text | Code (`cantus`) and readable name (`Cantus`) |
| `starts_at`, `ends_at` | ISO 8601 date-time, UTC | `ends_at` can be `null` |
| `location_name`, `address` | text | |
| `latitude`, `longitude` | number | Position for a map |
| `price` | number | In euro, `0` is free |
| `capacity` | number or `null` | `null` = no limit |
| `is_outdoor` | true/false | |
| `going` | number | How many people said they're going |
| `host` | text | Name of the organiser |
| `url` | text | The event page on our site |

### `GET /api/events/<id>/`

The same fields as above, plus `comment_count` (comments + replies) and `comments`.
Comments are sorted newest first, their replies oldest first (like a conversation):

```json
{
  "id": 1,
  "title": "Openingscantus WK",
  "...": "the other event fields",
  "comment_count": 2,
  "comments": [
    {
      "id": 7,
      "author": "Yanis",
      "author_username": "Yanis",
      "body": "Who else is going? Let's meet at the entrance 15 minutes before.",
      "created_at": "2026-12-09T15:13:38+00:00",
      "replies": [
        {"id": 25, "author": "Ahmed", "author_username": "Ahmed",
         "body": "Count me in, see you at the entrance!", "created_at": "2026-12-09T15:13:38+00:00"}
      ]
    }
  ]
}
```

`author` is the name shown on the site, `author_username` leads to their page: `/users/<author_username>/`.
An event that doesn't exist gives `404`.

### `GET /api/events/<id>/comments/`

Only the comments: `{"event": 1, "count": 2, "results": [ ...comments as above... ]}`.

### `GET /api/kringpunten/`

The league since `semester_start`, the same data the Kringpunten page shows (it reloads from here every few seconds):

- `circles`: `name`, `short_name`, `color`, `points`, `checkins`, `members`, sorted by points;
- `students`: the top students with `username`, `circle`, `color`, `points`, `checkins`;
- `venues`: per location `name`, `latitude`, `longitude`, the circle that owns it (`owner`, `null` if nobody)
  and a `ranking` of check-ins per circle (`circle`, `color`, `n`).

### Microdata

Event pages also carry [schema.org/Event](https://schema.org/Event) microdata (`itemscope`/`itemprop` in
`events/templates/events/event_detail.html`), so search engines recognise the name, date, place and organiser.

## Everyday Workflow
Every time you want to add a feature make a new branch. This is the easiest way to stay organised.
- Create a branch for every task:
  - `feature/<name>` for new functionality
  - `fix/<name>` for bug fixes
  - `docs/<name>` for documentation
```bash
git switch main
git pull
git switch -c feature/my-feature
```
After this you can just open it in any IDE.
- To see your changes on the website you can do the following
```bash
cd Webtech_VUB_events
source venv/bin/activate          # prompt shows (venv)
docker compose up -d --wait       # start the database
python manage.py runserver
```
And then just open <http://127.0.0.1:8000>.

If you are done for the day just commit by doing:
```bash
git status                       # check what changed
git add .                        # stage all changes
git commit -m "Add event list page"  # please give a useful name
git push origin <branch-name>    # push to GitHub
```
If you finished your feature open a pull request. This will merge your code to the main branch.
Try to not work on the same parts of the website in different branches this will cause merge conflicts.

If you start working on something again always first pull the up to date code with git pull.
- After every `git pull`, run:
  ```bash
  pip install -r requirements.txt
  python manage.py migrate
  ```

- **Log your hours** in the shared time sheet on the same day you worked. 
- https://docs.google.com/spreadsheets/d/1l63NvNomHOt0NzRcwLW-7G321yMWOKWz/edit?usp=sharing&ouid=113428561195025500800&rtpof=true&sd=tru
- YouTube tutorial for Django: https://www.youtube.com/watch?v=nGIg40xs9e4&t
  - This will of course not teach you everything but w3schools also has tutorials.

Any question contact AI first, if that doesn't work then me.
