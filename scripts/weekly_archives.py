"""Public, cached Friday snapshots needed by the historical price comparisons."""
import argparse
import sys
from datetime import timedelta
from pathlib import Path

sys.dont_write_bytecode = True

from archive_prices import FIRST_ARCHIVE, MIRROR, ORIGINAL, ArchiveCache
from metrics import START, WEEKS, write_csv


FIELDS = ("url", "observation_date", "access_date_utc", "status", "sha256", "detail")


def baseline_dates():
    first_friday=FIRST_ARCHIVE + timedelta(days=(4-FIRST_ARCHIVE.weekday()) % 7)
    return tuple(first_friday + timedelta(days=i) for i in range(0,(START-first_friday).days,7))


def study_dates():
    return tuple(week + timedelta(days=4) for week in WEEKS)


def archive_paths(folder, online, log_file, dates=None):
    cache=ArchiveCache(folder,online)
    snapshots={}
    dates=baseline_dates() if dates is None else tuple(dates)
    try:
        for i,d in enumerate(dates,1):
            primary=ORIGINAL.format(d)
            mirror=MIRROR.format(d.year,d)
            snapshots[d] = cache.get(primary,str(d)) or cache.get(mirror,str(d))
            if i in (1,5,len(dates)) or i % 15 == 0:
                print(f"{i}/{len(dates)} Fridays checked, {sum(p is not None for p in snapshots.values())} cached",flush=True)
            if online and (i==1 or i % 15 == 0):
                write_csv(log_file,cache.log,FIELDS)
    finally:
        if online or not log_file.exists():
            write_csv(log_file,cache.log,FIELDS)
    return snapshots


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache",type=Path,required=True)
    parser.add_argument("--manifest",type=Path,required=True)
    parser.add_argument("--download",action="store_true")
    parser.add_argument("--study", action="store_true", help="Fetch the 25 study Fridays instead of the prior baseline")
    args=parser.parse_args()
    result=archive_paths(args.cache,args.download,args.manifest,study_dates() if args.study else None)
    if not any(result.values()):
        raise SystemExit("No usable historical archives were found.")


if __name__=="__main__":
    main()
