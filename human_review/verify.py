"""从原始匿名回表离线复算双人评分和 P1 敏感性分析。"""

import hashlib
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]
from vcd.analysis import acl_audit as audit
from results.acl.p2.audit_checks.check import POOL, run as sensitivity

P2 = ROOT / "results/acl/p2"
RATINGS = [HERE / f"{person}_reviewed.csv" for person in "ab"]
SHA256 = (
    "1d5f3d859f67a028c9f77438cf4e16038498a796c681e4f833d7d6897781f091",
    "5ebaaf7d0a7b3f07b05fed24af204d084fc4fc23380c68382dedc91662af18fe",
)


def check_ratings() -> None:
    for path, expected in zip(RATINGS, SHA256, strict=True):
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f"{path.name} 与原始回表的 SHA-256 不一致")


def reconstruct_key() -> bytes:
    """按七列原文一一匹配，不依赖两张表的顺序或本机映射文件。"""
    sample = audit.draw(POOL)
    questions = audit._questions(sample)

    def text(row):
        return tuple(row[field] for field in audit.TEXT)

    lookup = {text(row): i for i, row in questions.items()}
    if len(lookup) != len(sample):
        raise ValueError("题面无法唯一标识全部抽样情境")
    key = {i: {"family_id": i} for i in sorted(sample)}
    for person, path in zip("ab", RATINGS, strict=True):
        rows = audit._read(path, audit.FORM)
        if len(rows) != len(sample) or {text(row) for row in rows} != lookup.keys():
            raise ValueError(f"{path.name} 的题面有缺失、重复或修改")
        for row in rows:
            key[lookup[text(row)]][person] = row["编号"]
    return audit._csv(audit.KEY, list(key.values()))


def main() -> None:
    check_ratings()
    with TemporaryDirectory() as folder:
        work = Path(folder)
        key = work / "key.csv"
        key.write_bytes(reconstruct_key())
        (work / "audit_design.json").write_bytes((P2 / "audit_design.json").read_bytes())
        audit.score(POOL, key, *RATINGS, out=work)
        for file in ("audit_summary.csv", "audit_summary.md"):
            if (work / file).read_bytes() != (P2 / file).read_bytes():
                raise ValueError(f"{file} 与裁决前复算结果不一致")
        expected = pd.read_csv(P2 / "audit_checks/sensitivity.csv")
        pd.testing.assert_frame_equal(sensitivity(key, RATINGS), expected, atol=1e-9, rtol=0)
    check_ratings()
    print(f"核验通过。两份回表未改动，480 个判断的汇总及 {len(expected)} 行敏感性结果均一致。")


if __name__ == "__main__":
    main()
