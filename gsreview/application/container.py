"""Composition root: rutas configurables; datos aprobados permanecen en su lugar."""

import os
from pathlib import Path
import yaml
from gsreview.infrastructure.store import Store
from gsreview.infrastructure.security import LocalCipher
from gsreview.application.auth import AuthService
from gsreview.analytics.artifacts import FrozenReader
from gsreview.application.review import ReviewService
from gsreview.application.reports import ReportService
from gsreview.application.backup import BackupService
from gsreview.application.settings import SettingsService
from gsreview.application.synthetic import SyntheticService
from gsreview.application.science import ScienceService
from gsreview.application.scenario_review import ScenarioReviewService
from gsreview.application.persistence import PersistenceService
from gsreview.application.assistant import AssistantService

APP_ROOT = Path(__file__).resolve().parents[2]


class Container:
    def __init__(self, runtime=None, source=None, clock=None):
        self.app_root = APP_ROOT
        default_source = (
            APP_ROOT.parent
            if (APP_ROOT.parent / "config/phase5.json").is_file()
            else APP_ROOT / "ci_artifacts"
        )
        self.source = Path(source or os.environ.get("GEOSLOPE_SOURCE", default_source)).resolve()
        self.runtime = Path(
            runtime or os.environ.get("GEOSLOPE_RUNTIME", APP_ROOT / "data/runtime")
        ).resolve()
        self.brand = yaml.safe_load(
            (APP_ROOT / "config/app_config.yaml").read_text(encoding="utf-8")
        )
        database_url = os.environ.get("DATABASE_URL")
        if os.environ.get("GEOSLOPE_REQUIRE_POSTGRES") == "1" and not database_url:
            raise RuntimeError("Falta DATABASE_URL para el entorno cloud")
        master_key = os.environ.get("GEOSLOPE_MASTER_KEY")
        if database_url and not master_key:
            raise RuntimeError("Falta GEOSLOPE_MASTER_KEY persistente")
        self.store = Store(self.runtime / "geoslope_review.db", database_url=database_url)
        self.cipher = LocalCipher(
            os.environ.get("GEOSLOPE_KEY_FILE", str(self.runtime / "master.key")), key=master_key
        )
        self.auth = AuthService(self.store, self.cipher, **({"clock": clock} if clock else {}))
        self.reader = FrozenReader(self.source, APP_ROOT / "config/frozen_manifest.json")
        self.reviews = ReviewService(self.auth, self.reader)
        self.reviews.import_initial()
        self.reports = ReportService(self.auth, self.reader, self.reviews)
        self.backups = BackupService(self.auth, self.reader, self.runtime / "backups")
        self.settings = SettingsService(self.auth)
        self.synthetic = SyntheticService(self.auth)
        self.science = ScienceService(self.auth, self.reader)
        self.scenario_reviews = ScenarioReviewService(
            self.auth, self.runtime / "scenario_reviews.db"
        )
        self.persistence = PersistenceService(self.auth)
        self.assistant = AssistantService(self.auth, self.reader, self.reviews, app_root=APP_ROOT)
