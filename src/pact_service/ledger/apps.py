import logging

from django.apps import AppConfig
from django.conf import settings

from pact.build_info import COMMIT_ENV, UNKNOWN_COMMIT

logger = logging.getLogger(__name__)


class LedgerConfig(AppConfig):
    name = "pact_service.ledger"
    label = "pact_ledger"
    verbose_name = "PACT decision log"

    def ready(self) -> None:
        if settings.PACT_CODE_COMMIT == UNKNOWN_COMMIT:
            logger.warning(
                "%s is missing or not a full git commit id. PACT will run, but decisions "
                "will record code_commit 'unknown' and evidence reports will flag them.",
                COMMIT_ENV,
            )
