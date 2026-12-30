# Safe Haul: weather-aware truck routing

A React and Django app that helps a truck driver pick the safest route. Enter an origin, a destination, a departure time and a load. The app finds up to three truck routes, checks the weather at each point for the time the truck will be there, and recommends one.

**Live app:** https://spotter-weather-routing-steel.vercel.app

## How a plan is made

```
Browser                               Django                        TomTom / Open-Meteo
  |-- trip ------------ /api/routes -->|-- truck routes ------------> TomTom
  |<- roads + places needing weather --|
  |-- hourly weather for those places ------------------------------> Open-Meteo
  |-- roads + weather ---- /api/plan -->|  risk, ranking, heatmap
  |<- finished plan -------------------|
```

1. Django asks TomTom for truck routes and places a checkpoint every 10, 25 or 50 miles, each with its arrival time. It also lays a grid of cells along the routes for the heatmap.
2. The browser fetches the weather. Open-Meteo limits requests by address, and a hosted server shares its address with strangers (see [Decisions](#decisions)).
3. Django rates every checkpoint, ranks the routes and explains its choice. It keeps nothing between the two calls, so there is no database.

| Where | What |
|---|---|
| `backend/trips/risk.py` | Weather and load to risk level |
| `backend/trips/ranking.py` | Compares routes |
| `backend/trips/checkpoints.py` | Checkpoints and arrival times |
| `backend/trips/corridor.py` | Heatmap cells |
| `backend/trips/tomtom.py`, `detours.py` | Routes, address search, extra routes when TomTom finds fewer than three |
| `backend/trips/open_meteo.py` | Which weather is needed, and reading it |
| `backend/trips/planner.py`, `views.py` | Puts it together, and the API |
| `frontend/src/weather.ts` | Fetches the weather |
| `frontend/src/components/` | Form, route cards, map, slider |

## Run it locally

You need Python 3.12 or newer, Node 22.13 or newer, and a free [TomTom API key](https://developer.tomtom.com/). Open-Meteo and the map tiles need no key.

```bash
# Terminal 1: Django on port 8000
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # then add your TOMTOM_API_KEY
python manage.py runserver

# Terminal 2: React on port 5173
cd frontend
npm install
npm run dev
```

Open http://localhost:5173.

**Tests** (no key or network needed):

```bash
cd backend && python manage.py test
cd frontend && npm test
```

**Hosting:** `vercel.json` runs both parts as one Vercel project. Set `TOMTOM_API_KEY` in its environment variables.

## Decisions

**Risk rules**
- **Gusts set the wind level.** The brief says "wind" without saying which kind. Gusts are what tip a trailer. In a year of hourly data at nine places on truck routes, most of them known for wind, steady wind never reached 45 mph, so the Severe and No Travel wind rules would never have applied. It is one constant, `USE_GUSTS` in `risk.py`.
- **There are no gaps between bands.** 34.5 mph is Moderate and 44.5 mph is High. A value on a shared edge takes the higher level, except that rain and snow must go over 1.00 and 3.0 to be No Travel, as the brief writes it.
- **The worst of wind, rain and snow** decides a checkpoint's level. Load rules apply to wind only.
- **Each hour is matched to the arrival.** Steady wind is read at the start of the hour. Gusts, rain and snow are read at its end, because those values cover the hour before.

**Recommendation**
- The order is the brief's: fewest Severe miles, fewest High miles, lowest average risk, shortest time.
- **A route with any No Travel checkpoint is never recommended.** If they all have one, the app says to delay the trip.
- **Average risk is compared to two decimals,** the same number shown on screen. This is the one departure from a literal reading: it stops differences nobody can see from adding hours.
- **Time comes last, so a mild risk can cost hours.** The app follows the brief's order, but always shows the extra time and says when the fastest route has no High or Severe miles.
- **Missing weather is "Unknown", never Low.** A route with gaps isn't recommended.

**Weather comes from the browser**
- Django fetched it at first. On Vercel, 1 of 10 test calls was refused because the shared address had used up its 10,000 calls for the day. Now each driver uses their own allowance, and Django still does all the scoring.
- The server checks what it is sent. Someone could still send it made-up weather, but nothing is stored, so they would only mislead themselves.

**Speed**
- Moving the slider makes no requests. Every hour is already in the plan, and only the cells whose level changed are recoloured.
- A 1,000-mile trip with three routes and a checkpoint every 10 miles took 7.6 s on the live site. About 4.5 s of that was TomTom.
- Dragging the slider on that trip ran at 60 frames a second on a laptop, and about 42 with its processor slowed four times.

## Limits
- US addresses only, departing within 10 days.
- Arrival times assume non-stop driving. The app warns about this on drives over 11 hours.
- Load is cargo only, 0 to 45,000 lb. TomTom also gets an assumed 35,000 lb empty truck, and speed is capped at 65 mph. Truck height, length and hazardous cargo aren't modelled.
- Weather between checkpoints isn't checked, so 10-mile spacing is the most detailed.
- Open-Meteo's free limit allows about two or three plans a minute, or one of the largest.
- The forecast is a weather model, not roadside sensors, and gets less certain further ahead.
- This is a demo, not safety advice.

## Credits
Routes and address search ©[TomTom](https://www.tomtom.com/en-gb/legal/product-attributions/). Weather by [Open-Meteo](https://open-meteo.com/) ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)), turned into risk levels here. Map tiles by [OpenFreeMap](https://openfreemap.org), © [OpenMapTiles](https://www.openmaptiles.org/), data from [OpenStreetMap](https://www.openstreetmap.org/copyright).
