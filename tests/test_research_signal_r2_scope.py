from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from botocore.awsrequest import AWSResponse
from botocore.httpsession import URLLib3Session

from crypto_autopilot.paper.cloud_budget_v0_1 import BudgetBlocked
from crypto_autopilot.paper.cloud_r2_store_v0_1 import BudgetedR2Store, PublicationScope
from crypto_autopilot.research.shared_signal_publish_v0_1 import _publication_keys


class PublicationScopeTests(TestCase):
    def setUp(self):
        self.signals, self.manifest, self.latest = _publication_keys("github-123-1")
        self.scope = PublicationScope("fixture", "fixture",
                                      frozenset((self.signals, self.manifest)), self.latest)
        self.reserve = Mock()
        self.store = BudgetedR2Store.from_credentials(
            account_id="fixture", bucket="fixture", access_key_id="fixture",
            secret_access_key="fixture", before_external=self.reserve,
            publication_scope=self.scope,
        )

    def test_sdk_sends_the_bound_publication_keys_and_conditions(self):
        def respond(request):
            return AWSResponse(request.url, 200, {}, SimpleNamespace(stream=lambda: iter(())))
        with patch.object(URLLib3Session, "send", side_effect=respond) as send:
            for key in (self.signals, self.manifest, self.latest):
                self.store.client.get_object(Bucket="fixture", Key=key)
                self.store.client.put_object(Bucket="fixture", Key=key, Body=b"x", IfNoneMatch="*")
            self.store.client.put_object(Bucket="fixture", Key=self.latest, Body=b"x",
                                         IfMatch='"previous-etag"')
        self.assertEqual(send.call_count, 7)
        self.assertEqual(self.reserve.call_count, 7)
        self.assertEqual(send.call_args.args[0].headers["If-Match"], b'"previous-etag"')

    def test_sdk_denies_out_of_scope_operations_before_charge_or_transport(self):
        client = self.store.client
        with patch.object(URLLib3Session, "send") as send:
            for method, args in [
                (client.list_objects_v2, {"Bucket": "fixture"}),
                (client.get_object, {"Bucket": "different", "Key": self.latest}),
                (client.get_object, {"Bucket": "fixture", "Key": _publication_keys("124")[0]}),
                (client.put_object, {"Bucket": "fixture", "Key": self.latest, "Body": b"x"}),
                (client.put_object, {"Bucket": "fixture", "Key": self.signals, "Body": b"x",
                                     "IfMatch": '"old"'}),
            ]:
                with self.subTest(args=args), self.assertRaises(BudgetBlocked):
                    method(**args)
        send.assert_not_called()
        self.reserve.assert_not_called()

    def test_prepared_request_must_still_match_the_logical_request(self):
        url = f"https://fixture.r2.cloudflarestorage.com/fixture/{self.latest}"
        args = {"Bucket": "fixture", "Key": self.latest, "IfMatch": '"expected"'}
        condition = {"If-Match": b'"expected"'}
        for method, destination, headers in [
            ("GET", url, condition),
            ("PUT", url.replace("https:", "http:"), condition),
            ("PUT", url.replace("fixture.r2", "other.r2"), condition),
            ("PUT", url.replace("/fixture/", "/other/"), condition),
            ("PUT", url.replace(self.latest, self.manifest), condition),
            ("PUT", url + "?other", condition),
            ("PUT", url, {**condition, "Host": "other.r2.cloudflarestorage.com"}),
            ("PUT", url, {}),
            ("PUT", url, {"If-Match": b'"different"'}),
            ("PUT", url, {**condition, "If-None-Match": "*"}),
        ]:
            with self.subTest(destination=destination, headers=headers), self.assertRaises(BudgetBlocked):
                self.scope.validate_send("PutObject", args, SimpleNamespace(
                    method=method, url=destination, headers=headers,
                ))
