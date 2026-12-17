import unittest, json, os
from unittest.mock import patch, MagicMock
import experiment as exp

@patch.object(exp,"URL","https://example.invalid/v1/chat/completions")
class ProxyTests(unittest.TestCase):
    def test_both(self):
        for provider in exp.MODELS:
            response=MagicMock()
            response.read.return_value=json.dumps(dict(choices=[dict(message=dict(content="ok"),finish_reason="stop")])).encode()
            response.headers={"x-litellm-key-max-budget":"100","x-litellm-key-spend":"1","x-litellm-response-cost":"0.01"}
            with patch.dict(os.environ,LLMPROXY_KEY="fake"), patch("urllib.request.urlopen") as send:
                send.return_value.__enter__.return_value=response
                row=exp.ask(provider,[],None)
                req=send.call_args.args[0]
                self.assertEqual(req.full_url,exp.URL)
                self.assertEqual(req.get_header("Authorization"),"Bearer fake")
                self.assertEqual(json.loads(req.data)["model"],exp.MODELS[provider])
                self.assertEqual(row["response"],"ok")
                budget=exp.Budget(.02)
                budget.record(row)
                self.assertEqual(budget.remaining,99)
                with self.assertRaises(RuntimeError):
                    budget.record(row)
    def test_missing(self):
        with self.assertRaises(RuntimeError):
            exp.Budget(5).record(exp.billing({}))
