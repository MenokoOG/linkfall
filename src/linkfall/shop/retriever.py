"""Pick the past jobs a role may lean on. Plain code: the same request always gets the same list.

The retriever only shortlists. The estimator model chooses from the list, so an eval measures
that choice and not only this lookup.
"""

import math
from collections.abc import Sequence
from typing import Final

from linkfall.shop.envelope import Envelope
from linkfall.shop.fixture import PastJob

TOP_K: Final = 5


def retrieve(
    jobs: Sequence[PastJob],
    *,
    part_number: str | None,
    family: str | None,
    material: str | None,
    envelope: Envelope | None,
    k: int = TOP_K,
) -> tuple[PastJob, ...]:
    """The k best jobs: same part first, then family, material, shape and size, then job id."""

    def rank(job: PastJob) -> tuple[bool, bool, bool, bool, float, str]:
        return (
            job.part_number != part_number,
            job.family != family,
            job.material != material,
            envelope is None or job.envelope.shape != envelope.shape,
            _size_gap(job.envelope, envelope),
            job.job_id,
        )

    return tuple(sorted(jobs, key=rank)[:k])


def _size_gap(job: Envelope, wanted: Envelope | None) -> float:
    if wanted is None:
        return 0.0
    return abs(math.log(job.volume_in3 / wanted.volume_in3))
