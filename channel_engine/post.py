"""Shorts only. All ages are hours since publication, views are cumulative."""
from bisect import bisect_right
from pathlib import Path
from shutil import copyfile
from tempfile import NamedTemporaryFile, TemporaryDirectory
from typing import Protocol
from zoneinfo import ZoneInfo

from .learn import record
from .review import approved, digest


def rates(points):
    """Use the bracketing readings when no sample lies exactly 12 h back."""
    hours = [h for h, _ in points]
    for h, views in points:
        target = h - 12
        i = bisect_right(hours, target)
        if i:
            a, x = points[i-1]
            b, y = points[i]
            yield (views - (x + (y-x)*(target-a)/(b-a))) / 12


def trajectory(points, age, history=(), *, public=True):
    """One ready Short. Empty readings require a known first post or prior age."""
    if age is None:
        return True, "first post"
    if not public:
        return True, "prior upload unavailable to viewers"
    if age >= 48:
        return True, "48 hour maximum hold"
    if not points:
        return False, "missing analytics for prior post"
    curve = list(rates(points))
    note = " (stale reading)" if age - points[-1][0] >= 6 else ""
    if not curve or points[-1][0] < 12:
        return points[-1][1] >= 10, f"{points[-1][1]} views before a full window, need 10" + note
    # Learn a floor from eight or more positive slopes, otherwise about one view per window.
    positive = sorted(r for series in [*history, points] for r in rates(series) if r > 0)
    floor = .0833
    if len(positive) >= 8:
        floor = max(floor, positive[int(.25 * (len(positive)-1))])
    now = curve[-1]
    if now <= floor:
        return True, f"{now:.2f} views/h at or below floor {floor:.2f}" + note
    # Protect a strong tail and a possible second wave, even after a big peak.
    threshold = min(.15 * max(curve), 100)
    if now > threshold:
        return False, f"{now:g} views/h above {threshold:g} views/h" + note
    if len(curve) > 1 and now > curve[-2]:
        return False, "view rate rising again" + note
    return True, f"{now:g} views/h at or below {threshold:g} views/h and falling" + note


def cadence(now, analytics, log, daily=1, held=False):
    """The daily lane uses cadence instead of trajectory. Merge delayed receipts."""
    if held:
        return False, "manual hold"
    ny = ZoneInfo("America/New_York")
    # Analytics lag. The newer time wins, so an old reading cannot hide today's post.
    posts = {k: max(d[k] for d in (log, analytics) if k in d) for k in {*log, *analytics}}
    today = sum(t.astimezone(ny).date() == now.astimezone(ny).date() for t in posts.values())
    gap = min(((now-t).total_seconds()/3600 for t in posts.values()), default=999)
    need = 6 if daily > 1 else 4  # stop clustered posts across midnight
    if today >= daily:
        return False, f"already posted {today} of {daily} today"
    if gap < need:
        return False, f"only {gap:g} hours since last post, need {need}"
    return True, f"{today} of {daily} today and spacing met"


class Publisher(Protocol):
    def publish(self, source: Path) -> Path: ...


class FakePublisher:
    def __init__(self, folder):
        self.folder = folder

    def publish(self, source):
        self.folder.mkdir(parents=True, exist_ok=True)
        # Content addressing makes a retry after a lost receipt idempotent.
        target = self.folder / (digest(source) + ".mp4")
        if target.is_symlink():
            raise ValueError("publication target is a link")
        if not target.exists():
            # A random new file, so a link planted in the folder cannot redirect the write.
            with NamedTemporaryFile(dir=self.folder, delete=False) as part:
                part.write(source.read_bytes())
            Path(part.name).replace(target)
        return target


def post(source, verdicts, gate, publisher: Publisher, receipt, *, agents=False):
    if not approved(source, verdicts, agents=agents):
        raise ValueError("need all independent passes on this export")
    allowed, why = gate()  # recheck at the point of publication
    if allowed:
        with TemporaryDirectory() as private:  # publish the reviewed bytes, even if the export changes now
            snapshot = Path(copyfile(source, Path(private) / source.name))
            if digest(snapshot) != verdicts[0].sha256:
                raise ValueError("export changed after review")
            target = publisher.publish(snapshot)
        if not target.is_file() or digest(target) != verdicts[0].sha256:
            raise ValueError("post verification failed")
        record(receipt, {"verified": True, "sha256": verdicts[0].sha256})
    return allowed, why
