from datetime import datetime, timedelta, timezone
from unittest import mock

from django.test import SimpleTestCase, override_settings

from routing.services import osrm, weather
from routing.services.http import UpstreamError


def straight_route(lon_offset, hours):
    coords = [(40.0, -100.0 + lon_offset * 0.01), (40.0 + lon_offset * 0.05, -97.0), (40.0, -94.0)]
    return osrm.Route(coords, [hours / 2, hours / 2], "test")


def flat_forecast(wind=5.0, rain=0.0, snow=0.0):
    def get_series(points, start, end):
        hours = int((end - start) // 3600) + 3
        series = weather.Series(
            start=int(start // 3600 * 3600) - 3600,
            wind=[wind] * hours, gust=[wind + 5] * hours,
            rain=[rain] * hours, snow=[snow] * hours, temp=[40.0] * hours,
        )
        return {weather.snap(p): series for p in points}
    return get_series


def departure(hours_from_now=2):
    return (datetime.now(timezone.utc) + timedelta(hours=hours_from_now)).isoformat()


@override_settings(ALLOWED_HOSTS=["testserver"])
class PlanApiTests(SimpleTestCase):
    def payload(self, **overrides):
        body = {
            "origin": {"lat": 40.0, "lon": -100.0},
            "destination": {"lat": 40.0, "lon": -94.0},
            "departure": departure(),
            "load_lb": 35_000,
            "interval_mi": 25,
        }
        body.update(overrides)
        return body

    def post(self, body):
        return self.client.post("/api/plan", body, content_type="application/json")

    @mock.patch("routing.planner.weather.get_series", side_effect=flat_forecast(wind=40))
    @mock.patch("routing.planner.osrm.get_routes")
    def test_plan_returns_three_ranked_routes(self, get_routes, _):
        get_routes.return_value = [straight_route(0, 6), straight_route(1, 7), straight_route(2, 8)]
        resp = self.post(self.payload(load_lb=45_000))
        self.assertEqual(resp.status_code, 200)
        data = resp.json()

        self.assertEqual([r["id"] for r in data["routes"]], ["A", "B", "C"])
        self.assertEqual(len(data["ranking"]), 3)
        # 40 mph + 45,000 lb is Severe everywhere.
        for route in data["routes"]:
            self.assertEqual(route["worst_label"], "Severe")
            self.assertTrue(all(c["risk_label"] == "Severe" for c in route["checkpoints"]))
            self.assertEqual(route["checkpoints"][0]["drivers"], ["wind"])

    @mock.patch("routing.planner.weather.get_series", side_effect=flat_forecast())
    @mock.patch("routing.planner.osrm.get_routes")
    def test_checkpoint_eta_follows_route_time(self, get_routes, _):
        get_routes.return_value = [straight_route(0, 6)]
        data = self.post(self.payload()).json()
        checkpoints = data["routes"][0]["checkpoints"]
        self.assertEqual(checkpoints[0]["eta"], data["departure"])
        self.assertAlmostEqual(checkpoints[-1]["eta"] - data["departure"], 6 * 3600, delta=2)
        self.assertEqual([c["eta"] for c in checkpoints], sorted(c["eta"] for c in checkpoints))

    def test_rejects_past_departure_and_bad_interval(self):
        resp = self.post(self.payload(departure=departure(-5), interval_mi=15))
        self.assertEqual(resp.status_code, 400)
        self.assertIn("departure", resp.json())
        self.assertIn("interval_mi", resp.json())

    @mock.patch("routing.planner.osrm.get_routes", side_effect=UpstreamError("down"))
    def test_upstream_failure_is_502(self, _):
        self.assertEqual(self.post(self.payload()).status_code, 502)


@override_settings(ALLOWED_HOSTS=["testserver"])
class HeatmapApiTests(SimpleTestCase):
    @mock.patch("routing.planner.weather.get_series", side_effect=flat_forecast(wind=30, rain=0.2))
    def test_heatmap_has_49_hours_per_cell(self, _):
        resp = self.client.post(
            "/api/heatmap",
            {"start": departure(), "load_lb": 20_000, "points": [[40.0, -100.0], [41.0, -99.0]]},
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        cells = resp.json()["cells"]
        self.assertEqual(len(cells), 2)
        self.assertEqual(len(cells[0]["risk"]), 49)
        self.assertEqual(cells[0]["wind"][0], 30)
        self.assertEqual(cells[0]["precip"][0], 20)
        self.assertEqual(cells[0]["risk"][0] // 10, 1)  # Moderate


@override_settings(CACHES={"default": {"BACKEND": "django.core.cache.backends.dummy.DummyCache"}})
class GeocodeFallbackTests(SimpleTestCase):
    def test_falls_back_when_photon_is_unreachable(self):
        open_meteo = {"results": [
            {"name": "Denver", "admin1": "Colorado", "country": "United States",
             "latitude": 39.74, "longitude": -104.98},
        ]}

        def fake_get_json(url, params=None, timeout=None):
            if "photon" in url:
                raise UpstreamError("connection refused")
            self.assertEqual(params["name"], "Denver")
            return open_meteo

        with mock.patch("routing.services.geocode.get_json", side_effect=fake_get_json):
            resp = self.client.get("/api/geocode", {"q": "Denver, CO"})

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["results"], [
            {"label": "Denver, Colorado, United States", "lat": 39.74, "lon": -104.98},
        ])
