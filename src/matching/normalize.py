"""Team-name normalization so the same game can be matched across platforms.

Each platform writes teams differently ("LAL", "Lakers", "Los Angeles Lakers").
We map any of those to a single canonical nickname (e.g. "lakers"). The
recognizer scans a free-text title and returns the canonical teams it finds,
which the matcher uses to group equivalent markets.

Coverage is intentionally limited to the leagues in config.yaml (NBA, NFL).
Add leagues by extending TEAMS.
"""

from __future__ import annotations

import re

# canonical_nickname -> aliases (lowercase). City and full name both map here.
TEAMS: dict[str, dict[str, list[str]]] = {
    "NBA": {
        "hawks": ["atlanta", "atlanta hawks"],
        "celtics": ["boston", "boston celtics"],
        "nets": ["brooklyn", "brooklyn nets"],
        "hornets": ["charlotte", "charlotte hornets"],
        "bulls": ["chicago", "chicago bulls"],
        "cavaliers": ["cleveland", "cleveland cavaliers", "cavs"],
        "mavericks": ["dallas", "dallas mavericks", "mavs"],
        "nuggets": ["denver", "denver nuggets"],
        "pistons": ["detroit", "detroit pistons"],
        "warriors": ["golden state", "golden state warriors", "gsw"],
        "rockets": ["houston", "houston rockets"],
        "pacers": ["indiana", "indiana pacers"],
        "clippers": ["la clippers", "los angeles clippers", "lac"],
        "lakers": ["la lakers", "los angeles lakers", "lal"],
        "grizzlies": ["memphis", "memphis grizzlies"],
        "heat": ["miami", "miami heat"],
        "bucks": ["milwaukee", "milwaukee bucks"],
        "timberwolves": ["minnesota", "minnesota timberwolves", "wolves"],
        "pelicans": ["new orleans", "new orleans pelicans"],
        "knicks": ["new york knicks", "ny knicks"],
        "thunder": ["oklahoma city", "oklahoma city thunder", "okc"],
        "magic": ["orlando", "orlando magic"],
        "76ers": ["philadelphia", "philadelphia 76ers", "sixers", "phila"],
        "suns": ["phoenix", "phoenix suns"],
        "trail blazers": ["portland", "portland trail blazers", "blazers"],
        "kings": ["sacramento", "sacramento kings"],
        "spurs": ["san antonio", "san antonio spurs"],
        "raptors": ["toronto", "toronto raptors"],
        "jazz": ["utah", "utah jazz"],
        "wizards": ["washington wizards"],
    },
    "NFL": {
        "cardinals": ["arizona", "arizona cardinals"],
        "falcons": ["atlanta", "atlanta falcons"],
        "ravens": ["baltimore", "baltimore ravens"],
        "bills": ["buffalo", "buffalo bills"],
        "panthers": ["carolina", "carolina panthers"],
        "bears": ["chicago", "chicago bears"],
        "bengals": ["cincinnati", "cincinnati bengals"],
        "browns": ["cleveland", "cleveland browns"],
        "cowboys": ["dallas", "dallas cowboys"],
        "broncos": ["denver", "denver broncos"],
        "lions": ["detroit", "detroit lions"],
        "packers": ["green bay", "green bay packers"],
        "texans": ["houston", "houston texans"],
        "colts": ["indianapolis", "indianapolis colts"],
        "jaguars": ["jacksonville", "jacksonville jaguars", "jags"],
        "chiefs": ["kansas city", "kansas city chiefs"],
        "raiders": ["las vegas", "las vegas raiders"],
        "chargers": ["los angeles chargers", "la chargers"],
        "rams": ["los angeles rams", "la rams"],
        "dolphins": ["miami", "miami dolphins"],
        "vikings": ["minnesota", "minnesota vikings"],
        "patriots": ["new england", "new england patriots", "pats"],
        "saints": ["new orleans", "new orleans saints"],
        "giants": ["new york giants", "ny giants"],
        "jets": ["new york jets", "ny jets"],
        "eagles": ["philadelphia", "philadelphia eagles"],
        "steelers": ["pittsburgh", "pittsburgh steelers"],
        "49ers": ["san francisco", "san francisco 49ers", "niners"],
        "seahawks": ["seattle", "seattle seahawks"],
        "buccaneers": ["tampa bay", "tampa bay buccaneers", "bucs"],
        "titans": ["tennessee", "tennessee titans"],
        "commanders": ["washington commanders"],
    },
}


def _clean(text: str) -> str:
    return re.sub(r"[^a-z0-9 ]", " ", (text or "").lower())


def normalize_team(name: str, sport: str) -> str | None:
    """Map a single team string to its canonical nickname within a sport."""
    table = TEAMS.get(sport.upper())
    if not table:
        return None
    cleaned = _clean(name).strip()
    for canon, aliases in table.items():
        if cleaned == canon or cleaned in aliases:
            return canon
        # substring match for e.g. "Los Angeles Lakers Moneyline"
        if canon in cleaned or any(a in cleaned for a in aliases):
            return canon
    return None


def recognize_teams(text: str, sport: str) -> list[str]:
    """Return canonical teams (in order of first appearance) found in `text`."""
    table = TEAMS.get(sport.upper())
    if not table:
        return []
    cleaned = _clean(text)
    found: list[tuple[int, str]] = []
    for canon, aliases in table.items():
        pos = min(
            (cleaned.find(tok) for tok in [canon, *aliases] if tok in cleaned),
            default=-1,
        )
        if pos >= 0:
            found.append((pos, canon))
    found.sort()
    # dedupe preserving order
    out: list[str] = []
    for _, canon in found:
        if canon not in out:
            out.append(canon)
    return out


def detect_sport(text: str, candidate_sports: list[str]) -> str | None:
    """Pick the sport whose team set best matches the text (>=2 teams wins)."""
    best, best_n = None, 0
    for sport in candidate_sports:
        n = len(recognize_teams(text, sport))
        if n > best_n:
            best, best_n = sport, n
    return best if best_n >= 1 else None
