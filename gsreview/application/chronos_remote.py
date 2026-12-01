"""Candidate remote inference transport. Disabled unless explicitly configured."""
import hmac
import json
import os
import ssl
import urllib.request
from urllib.parse import urlsplit

import numpy as np

from gsreview.domain.rules import ValidationError


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("Redirects forbidden")


def configured():
    url = os.environ.get("GEOSLOPE_CHRONOS_URL", "")
    token = os.environ.get("GEOSLOPE_CHRONOS_TOKEN", "")
    try:
        p = urlsplit(url)
        return bool(p.scheme == "https" and p.hostname and not p.username
                    and not p.password and not p.query and not p.fragment
                    and len(token) >= 32)
    except ValueError:
        return False


def predict_remote(jobs, spec):
    if not configured():
        raise ValidationError("Servicio Chronos remoto no configurado.")
    try:
        if not 1 <= len(jobs) <= 4:
            raise ValueError("Invalid batch")
        payload = []
        for job in jobs:
            steps = job["steps"]
            history = np.asarray(job["history"], dtype=float)
            if (history.ndim != 1 or np.isinf(history).any()
                    or type(steps) is not int or not 1 <= steps <= spec["prediction_limit"]):
                raise ValueError("Invalid series")
            history = history[-spec["context_limit"]:]
            if np.isfinite(history).sum() < 20:
                raise ValueError("Insufficient history")
            payload.append({"history": [float(x) if np.isfinite(x) else None for x in history],
                            "steps": steps})
        req = urllib.request.Request(
            os.environ["GEOSLOPE_CHRONOS_URL"].rstrip("/") + "/predict",
            data=json.dumps(payload, allow_nan=False).encode(),
            headers={"Authorization": "Bearer " + os.environ["GEOSLOPE_CHRONOS_TOKEN"],
                     "Content-Type": "application/json"}, method="POST")
        opener = urllib.request.build_opener(NoRedirect(), urllib.request.HTTPSHandler(context=ssl.create_default_context()))
        with opener.open(req, timeout=120) as response:
            raw = response.read(1024 * 1024 + 1)
        if len(raw) > 1024 * 1024:
            raise ValueError("Response too large")
        result = json.loads(raw)
        runtime = result["runtime"]
        if runtime["model_id"] != spec["model_id"] or not hmac.compare_digest(runtime["revision"], spec["revision"]):
            raise ValueError("Unexpected model")
        if len(result["predictions"]) != len(payload):
            raise ValueError("Invalid output")
        for prediction, job in zip(result["predictions"], payload, strict=True):
            arr = np.asarray(prediction, dtype=float)
            if arr.shape != (job["steps"], 3) or not np.isfinite(arr).all() or (np.diff(arr, axis=1) < 0).any():
                raise ValueError("Invalid quantiles")
        return result
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise ValidationError("Chronos remoto no completó el pronóstico; no se generan sustitutos.") from exc
