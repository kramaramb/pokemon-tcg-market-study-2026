"""Publication-size charts with direct labels and renderer-checked bounds."""

from itertools import combinations
from math import isfinite, nan
from statistics import mean

import matplotlib

matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter, MaxNLocator

from metrics import WEEKS, WINDOW, number


BG = '#101720'
INK = '#edf4f9'
MUTED = '#b1bfcc'
GRID = '#314052'
TEAL = '#72e4cc'
GOLD = '#ffcb80'
CORAL = '#ff9f9c'
VIOLET = '#cbb6ff'


def check_labels(fig, ax, annotations):
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    labels = [*fig.texts, *ax.get_xticklabels(), *ax.get_yticklabels(), *annotations]
    boxes = [(t.get_text(), t.get_window_extent(renderer).expanded(1.02, 1.10))
             for t in labels if t.get_visible() and t.get_text()]
    for label, box in boxes:
        if not (fig.bbox.contains(box.x0, box.y0) and fig.bbox.contains(box.x1, box.y1)):
            raise ValueError(f'Chart label outside frame: {label}')
    for (left, a), (right, b) in combinations(boxes, 2):
        if a.overlaps(b):
            raise ValueError(f'Chart labels overlap: {left} / {right}')


def direct_labels(ax, endpoints):
    ymin, ymax = ax.get_ylim()
    gap = (ymax - ymin) * 0.085
    ordered = sorted(endpoints, key=lambda e: e[1])
    placed = []
    for _, y, _, _ in ordered:
        placed.append(max(y, ymin + gap / 2, placed[-1] + gap if placed else ymin))
    if placed and placed[-1] > ymax - gap / 2:
        placed[-1] = ymax - gap / 2
        for i in range(len(placed) - 2, -1, -1):
            placed[i] = min(placed[i], placed[i + 1] - gap)
    left, right = ax.get_xlim()
    axis_unit = (right-left)/25.1
    annotations = []
    for (x, y, name, color), height in zip(ordered, placed):
        ax.plot([x, right + 0.64 * axis_unit], [y, height], color=color, lw=1.5, alpha=0.85, clip_on=False)
        annotations.append(ax.text(right + 0.83 * axis_unit, height, name, color=color, fontsize=18,
                                   va='center', ha='left', fontweight='bold', clip_on=False))
    return annotations


def graph(output, title, subtitle, footer, lines, release_weeks, formatter, *, index=False, dates=WEEKS, study_start=None):
    with plt.rc_context({'font.family': 'DejaVu Sans', 'axes.unicode_minus': True}):
        fig = plt.figure(figsize=(16, 9), dpi=100, facecolor=BG)
        try:
            ax = fig.add_axes([0.096, 0.175, 0.65, 0.585], facecolor=BG)
            fig.text(0.060, 0.907, title, fontsize=32, fontweight='bold', color=INK, va='top')
            fig.text(0.060, 0.832, subtitle, fontsize=17, color=MUTED, va='top')
            fig.text(0.060, 0.077, footer, fontsize=14, color=MUTED, va='center')
            for week in release_weeks:
                ax.axvspan(week - 0.40, week + 0.40, color='#456079', alpha=0.32, lw=0)
            if study_start is not None:
                ax.axvspan(study_start - 0.5, len(dates) - 0.45, color='#456079', alpha=0.27, lw=0)
            if index:
                ax.axhline(100, color='#617387', lw=1.4, dashes=(3, 4))
            ax.grid(axis='y', color=GRID, lw=1)
            ax.set_axisbelow(True)
            endpoints = []
            for name, color, values, linestyle in lines:
                ax.plot(range(len(dates)), values, color=color, linestyle=linestyle, lw=3.4, solid_capstyle='round')
                valid = [(i, y) for i, y in enumerate(values) if isfinite(y)]
                if valid and name:
                    endpoint_x, endpoint_y = valid[-1]
                    ax.scatter([endpoint_x], [endpoint_y], color=color, s=37, linewidth=0, zorder=4)
                    endpoints.append((endpoint_x, endpoint_y, name, color))
            ax.set_xlim(-0.55, len(dates)-0.45)
            ax.margins(y=0.14)
            ax.yaxis.set_major_locator(MaxNLocator(nbins=6, prune='both'))
            ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: formatter(v)))
            if dates is WEEKS:
                xticks = range(0, len(dates), 4)
                ticks = [f'{dates[i]:%b} {dates[i].day}' for i in xticks]
            else:
                xticks = range(0, len(dates), 21)
                ticks = [f"{dates[i]:%b '%y}" for i in xticks]
            ax.set_xticks(list(xticks), ticks)
            ax.tick_params(axis='both', labelsize=15, length=0, colors=MUTED, pad=10)
            for spine in ax.spines.values():
                spine.set_visible(False)
            labels = direct_labels(ax, endpoints)
            check_labels(fig, ax, labels)
            fig.savefig(output, dpi=100, facecolor=BG, metadata={'Author': '@Kramaramb', 'Title': title})
        finally:
            plt.close(fig)


def values(rows, measure, *, rebase=False):
    observed = [number(row[measure]) for row in rows]
    if rebase:
        base = mean(y for y in observed[:WINDOW] if y is not None)
        observed = [100 * y / base if y is not None else None for y in observed]
    return [nan if y is None else y for y in observed]


def price_chart(output, by_scope, scope, title):
    dates = by_scope[scope]
    observed = values(dates,"real_spend",rebase=True)
    carry = values(dates,"real_spend_carry",rebase=True)
    last = max(i for i,y in enumerate(observed) if isfinite(y))
    spend = [("Real spend",TEAL,observed,"-")]
    if last < len(dates)-1:
        spend = [("",TEAL,observed,"-"),("Real spend",TEAL,[nan]*last+carry[last:],"--")]
    graph(output,title,"Opening four weeks = 100  ?  June 1?November 22, 2026",
          "Solid spend uses observed CPI. Dashed spend holds October CPI through November.",
          spend+[("Market Price",VIOLET,values(dates,"price_index",rebase=True),"-"),
                 ("Units sold",GOLD,values(dates,"units",rebase=True),":")],
          (),lambda n:f"{n:.0f}",index=True)


def history_chart(output, records, title, cut):
    from metrics import START, day

    lookup={(r["scope"],day(r["date"])):number(r["quote_index"]) for r in records}
    dates=sorted(day(r["date"]) for r in records if r["scope"]=="all")
    lines=[]
    for scope,label,color in cut:
        data=[lookup.get((scope,d),None) for d in dates]
        lines.append((label,color,[v if v is not None else nan for v in data],"-"))
    graph(output,title,"Friday observations  ?  Opening June 2026 average = 100",
          "Shading shows the 2026 test. Early coverage is limited to categories and printings in the saved catalog.",
          lines,(),lambda v:f"{v:.0f}",dates=dates,index=True,
          study_start=next(i for i,d in enumerate(dates) if d>=START))


def render_charts(output, by_scope, history, cadence):
    from metrics import START, day

    output.mkdir(parents=True,exist_ok=True)
    for name,scope,title in (
       ("spend-vs-price.png","all","Real spend and prices across all products"),
       ("singles-spend-vs-price.png","singles","Raw singles spend and prices"),
       ("sealed-spend-vs-price.png","sealed","Sealed spend and prices"),
    ):
        price_chart(output/name,by_scope,scope,title)
    history_chart(output/"historical-prices.png",history,"The price backdrop before June 2026",
                  [("all","All products",TEAL),("singles","Raw singles",VIOLET),("sealed","Sealed",GOLD)])
    history_chart(output/"historical-cohorts.png",history,"Friday price histories by release year",
                  [(y,f"{y} releases",c) for y,c in (("2023",VIOLET),("2024",GOLD),("2025",CORAL),("2026",TEAL))])
    d=[day(r["friday"]) for r in cadence]
    graph(output/"release-cadence.png","How much of the market is recently released?",
          "Verified English expansion groups released in the prior eight weeks",
          "Spending is only available for the shaded 2026 test weeks. Price weight uses Friday quote baskets.",
          [("Quote value",VIOLET,values(cadence,"recent_set_quote_share_pct"),"-"),
           ("Estimated spend",TEAL,values(cadence,"recent_set_spend_share_pct"),"-"),
           ("Units sold",GOLD,values(cadence,"recent_set_unit_share_pct"),":")],
          (),lambda n:f"{n:.0f}%",dates=d,study_start=next(i for i,x in enumerate(d) if x>=START))
    marks=[i for i,r in enumerate(by_scope["all"]) if r["launch_week"]=="1"]
    graph(output/"sensitivity-spend.png","Sensitivity to excluding products",
          "Real estimated spend. Opening four weeks = 100",
          "October CPI is held through November. Shading marks the three English expansion launch weeks.",
          [(label,color,values(by_scope[scope],"real_spend_carry",rebase=True),"-")
           for scope,label,color in (("all","All products",TEAL),("without","Without two sets",GOLD),("fixed","Fixed June",CORAL))],
          marks,lambda n:f"{n:.0f}",index=True)
