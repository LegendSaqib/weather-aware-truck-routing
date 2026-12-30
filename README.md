# Weather-Aware Truck Routing

A React and Django app that compares three truck routes by the weather the truck will meet on each one, then recommends the safest. Enter an origin, destination, departure time and load weight to see routes, checkpoints, arrival times and risk on a map, with a corridor heatmap for the 48 hours after departure.

## Run it locally

You need Python 3.14 and Node 22. No API keys are required.

```bash
cd backend
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
python manage.py runserver
```

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. The dev server forwards `/api` to Django on port 8000.

Tests: `python manage.py test api` in `backend`, and `npm test` in `frontend`. They use fake providers and need no network.

## Deploy

The `Dockerfile` builds the frontend and serves it from Django, so there is one service and one URL. `render.yaml` describes it for Render: create a Blueprint from this repository. On any other host, run the image with `SECRET_KEY` and `ALLOWED_HOSTS` set. `backend/.env.example` lists every setting.

## How a trip is planned

1. **Routes.** The routing service's own alternatives come first. If there are fewer than three distinct ones, the app adds detours through main roads on either side of the trip. Near-duplicates and very slow detours are dropped.
2. **Checkpoints.** One at the origin, one every 10, 25 or 50 miles, and one at the destination. Each has an ETA from the route's own driving times.
3. **Weather.** Each checkpoint reads the forecast for its ETA. Wind is interpolated between hours. Rain and snow use the hour that contains the ETA.
4. **Risk.** Wind, rain and snow are classified separately, load rules can raise the wind level, and the worst of the three is the checkpoint's risk.
5. **Recommendation.** A checkpoint stands for the road halfway to each neighbour, which gives miles at each risk level. Routes are then compared in the order below.

### Ranking

1. Fewest No Travel miles
2. Fewest Severe miles
3. Fewest High miles
4. Lowest average risk (0 to 4, weighted by miles)
5. Shortest travel time

Steps 2 to 5 are the brief's order. Step 1 is added because No Travel is worse than Severe. If every route has No Travel miles, the app recommends none of them.

## Decisions where the brief was open

- **Shared boundaries.** The table lists 0.25 in/hr under both Moderate and High. A shared value takes the higher level. Exactly 1.00 in/hr of rain and 3.0 in/hr of snow stay Severe, because No Travel is written as "greater than".
- **Wind** means sustained wind at 10 m. Gusts are shown but not scored.
- **The heatmap's hour 0 is the departure time**, so the slider shows the weather around the truck as it moves.
- **Rounding.** Miles are compared to the nearest mile and average risk to two decimals, so meaningless differences count as ties. Wind is classified at 0.1 mph and shown the same way, so the number on screen always matches its risk level.
- **Order over balance.** The preference order is applied strictly: a route with a lower average risk wins even when it takes much longer. Each card shows both, so the driver can choose another.
- **Map views.** Light, Streets, Satellite and Dark. Changing the view keeps the trip, the position and the forecast hour.

## Limits

- Valhalla has a truck profile but its public server stops at 1,500 km. Longer trips use OSRM, whose times are for cars. So do trips where Valhalla finds fewer than three routes. The app says so beside the recommendation.
- Load weight affects the wind rules, and Valhalla's choice of roads. It does not change OSRM routes.
- Place search uses Photon. If it is down, Open-Meteo answers instead, which knows cities and postcodes but not street addresses.
- ETAs are continuous driving, without rest stops or live traffic.
- Departures can be up to 10 days ahead, so the forecast covers the drive and the heatmap.
- Nearby points share a forecast cell of about 7 miles. Long trips with dense checkpoints use larger cells to stay inside Open-Meteo's free quota.
- Satellite photos come from Esri's public tile server. A commercial product needs an ArcGIS account for them.
- The default services are free public servers with fair-use limits. Production traffic should use paid or self-hosted ones, set through environment variables.

## Performance

- Routes appear first and the heatmap follows in a second request.
- The heatmap response holds all 49 hours, so moving the slider makes no requests.
- Pixel weights are computed once per trip. Each frame is then a weighted sum onto a small canvas that the GPU scales, about 1 ms of work.
- Playback time lives outside React state, so only the slider re-renders.

## Code map

```
backend/api/domain/     rules with no I/O: risk, checkpoints, ranking, geometry, heatmap grid
backend/api/services/   routing, weather and place search clients, and the trip planner
backend/api/            validation, views and error format
frontend/src/lib/       heatmap painting, truck position, playback clock
frontend/src/components form, route list, checkpoint table, map, forecast slider
```

| Endpoint | Purpose |
| --- | --- |
| `GET /api/places/?q=` | Place search |
| `POST /api/trips/` | Three ranked routes with checkpoints |
| `POST /api/heatmap/` | 49 hours of conditions for the corridor grid |
| `GET /api/health/` | Health check |

Data: [Valhalla](https://valhalla.github.io/valhalla/), [OSRM](https://project-osrm.org/), [Photon](https://photon.komoot.io/), [Open-Meteo](https://open-meteo.com/), [OpenFreeMap](https://openfreemap.org/), [Esri World Imagery](https://www.arcgis.com/home/item.html?id=10df2279f9684e4a9f6a7f08febac2a9) and OpenStreetMap contributors.
