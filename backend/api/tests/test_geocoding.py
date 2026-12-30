from unittest.mock import patch

from django.core.cache import cache
from django.test import SimpleTestCase

from api.services.geocoding import OUTAGE_KEY, search_places
from api.services.http import ProviderError

DOWN = ProviderError("Photon", "could not be reached")


def result(name, state="Texas", country="US", lat=32.8, lon=-96.8, code="PPL"):
    return {
        "name": name,
        "admin1": state,
        "country_code": country,
        "latitude": lat,
        "longitude": lon,
        "feature_code": code,
    }


class BackupSearchTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.photon = DOWN
        self.backup = {}  # results by the name searched for
        self.calls = []
        patcher = patch("api.services.geocoding.fetch_json", self.fetch)
        patcher.start()
        self.addCleanup(patcher.stop)

    def fetch(self, provider, method, url, *, params, **kwargs):
        self.calls.append(provider)
        answer = self.photon if provider == "Photon" else self.backup
        if isinstance(answer, Exception):
            raise answer
        return answer if provider == "Photon" else {"results": answer.get(params["name"], [])}

    def test_backup_answers_when_photon_is_down(self):
        self.backup = {"dallas": [result("Dallas")]}
        self.assertEqual(
            search_places("Dallas"), [{"label": "Dallas, Texas, US", "lat": 32.8, "lon": -96.8}]
        )

    def test_backup_is_not_used_when_photon_answers(self):
        self.photon = {"features": []}
        self.assertEqual(search_places("nowhere"), [])
        self.assertEqual(self.calls, ["Photon"])

    def test_photon_is_left_alone_for_a_while_and_then_tried_again(self):
        self.backup = {"dallas": [result("Dallas")], "austin": [result("Austin")]}
        search_places("dallas")
        search_places("austin")
        self.assertEqual(self.calls, ["Photon", "Open-Meteo", "Open-Meteo"])
        cache.delete(OUTAGE_KEY)
        self.photon = {"features": []}
        search_places("houston")
        self.assertEqual(self.calls[-1], "Photon")

    def test_state_may_follow_without_a_comma(self):
        self.backup = {
            "dallas, texas": [result("Dallas")],
            "charlotte, north carolina": [result("Charlotte", "North Carolina")],
        }
        self.assertEqual(search_places("dallas texas")[0]["label"], "Dallas, Texas, US")
        self.assertEqual(
            search_places("charlotte north carolina")[0]["label"], "Charlotte, North Carolina, US"
        )

    def test_towns_come_first_and_other_continents_are_left_out(self):
        self.backup = {
            "dallas": [
                result("Dallas Love Field", code="AIRP"),
                result("Dallas", "Moray", "GB", lat=57.6, lon=-3.6),
                result("Dallas"),
            ]
        }
        labels = [place["label"] for place in search_places("dallas")]
        self.assertEqual(labels, ["Dallas, Texas, US", "Dallas Love Field, Texas, US"])

    def test_nothing_found_by_the_backup_is_reported_as_an_outage(self):
        for _ in range(2):  # also while Photon is being left alone
            with self.assertRaises(ProviderError) as caught:
                search_places("1600 pennsylvania avenue")
            self.assertEqual(caught.exception.provider, "Photon")

    def test_both_services_down(self):
        self.backup = ProviderError("Open-Meteo", "could not be reached")
        with self.assertRaises(ProviderError):
            search_places("dallas")
