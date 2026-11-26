"""TD2310 Chapter 10: Geospatial and Hierarchical visualizations.
"""
from pathlib import Path
import json
import math
import pandas as pd
import matplotlib
matplotlib.use("Agg")  # Save figures without requiring a GUI.
import matplotlib.pyplot as plt
from matplotlib.colors import Normalize
from matplotlib.cm import ScalarMappable
from matplotlib.patches import PathPatch, Rectangle
from matplotlib.path import Path as MplPath
from matplotlib.ticker import FormatStrFormatter
import numpy as np
import plotly.express as px
import plotly.graph_objects as go

BASE = Path(__file__).resolve().parent
OUT = BASE / 'chapter10_visualizations'
OUT.mkdir(exist_ok=True)
workbook = BASE / 'mapsdummydataset.xlsx'
boundary_file = BASE / 'brunei_districts.geojson'

districts = pd.read_excel(workbook, sheet_name='District Data')
centres = pd.read_excel(workbook, sheet_name='Location Data')
districts['Requests_per_1000'] = 1000 * districts['Service_Requests'] / districts['Synthetic_Population']
rate = districts.set_index('District')['Requests_per_1000'].to_dict()

# Optional true district boundaries. No online downloads or tiles are used.
def district_name(properties):
    for value in properties.values():
        if isinstance(value, str):
            name = value.lower()
            if 'muara' in name:
                return 'Brunei-Muara'
            for d in ('Belait', 'Tutong', 'Temburong'):
                if d.lower() in name:
                    return d
    return None

boundaries = {}
if boundary_file.exists():
    try:
        data = json.loads(boundary_file.read_text(encoding='utf-8-sig'))
        for feature in data['features']:
            name = district_name(feature['properties'])
            geom = feature['geometry']
            if name in rate and geom['type'] in ('Polygon', 'MultiPolygon'):
                polygons = [geom['coordinates']] if geom['type'] == 'Polygon' else geom['coordinates']
                boundaries.setdefault(name, []).extend(polygons)
        if set(boundaries) != set(rate):
            raise ValueError('GeoJSON must contain all four named districts.')
        for polygons in boundaries.values():
            for polygon in polygons:
                for ring in polygon:
                    if any(not (113 < p[0] < 117 and 3 < p[1] < 6) for p in ring):
                        raise ValueError('Use WGS 84 longitude/latitude coordinates.')
        print('Using local Brunei district boundaries.')
    except (ValueError, KeyError, TypeError, IndexError, OSError) as e:
        print('Boundary file could not be used:', e)
        boundaries = {}
else:
    print('No local GeoJSON: producing a labelled schematic and coordinate plots.')

# Draw geographic polygons, including islands and holes (GeoJSON ring orientation).
def draw_boundaries(ax, fills=None):
    for name, polygons in boundaries.items():
        for polygon in polygons:
            vertices, codes = [], []
            for j, ring in enumerate(polygon):
                xy = np.array(ring, dtype=float)[:, :2]
                if not np.allclose(xy[0], xy[-1]):
                    xy = np.vstack([xy, xy[0]])
                # Exterior and interior rings must have opposite winding.
                signed = np.sum(xy[:-1,0]*xy[1:,1] - xy[1:,0]*xy[:-1,1])
                if (j == 0 and signed < 0) or (j > 0 and signed > 0):
                    xy = xy[::-1]
                vertices.extend(xy)
                codes.extend([MplPath.MOVETO] + [MplPath.LINETO]*(len(xy)-2) + [MplPath.CLOSEPOLY])
            ax.add_patch(PathPatch(MplPath(vertices, codes),
                                   facecolor=fills[name] if fills else '0.93',
                                   edgecolor='0.35', linewidth=0.7, zorder=1))
    ax.autoscale_view()

def geographic_axes(ax):
    ax.set_xlabel('Longitude (°E)')
    ax.set_ylabel('Latitude (°N)')
    # Local latitude/longitude approximation; suitable for this small region.
    ax.set_aspect(1 / math.cos(math.radians(4.75)))
    ax.xaxis.set_major_formatter(FormatStrFormatter('%.2f'))
    ax.yaxis.set_major_formatter(FormatStrFormatter('%.2f'))
    ax.grid(alpha=0.25)
    ax.set_axisbelow(True)
    ax.margins(0.12)

def save(fig, name):
    fig.tight_layout()
    path = OUT / name
    fig.savefig(path, dpi=180, bbox_inches='tight')
    plt.close(fig)
    print('Saved:', path)

# 1. CHOROPLETH: normalized service demand, not raw counts.
# If no true polygons are present, show a tile-based schematic instead.
norm = Normalize(vmin=0, vmax=max(rate.values()))
cmap = plt.get_cmap('Blues')
colors = {name: cmap(norm(value)) for name, value in rate.items()}
fig, ax = plt.subplots(figsize=(9, 6))
if boundaries:
    draw_boundaries(ax, colors)
    geographic_axes(ax)
    ax.set_title('Choropleth: service requests per 1,000 residents')
    for row in districts.itertuples(index=False):
        ax.annotate(f'{row.District}\n{row.Requests_per_1000:.0f}',
                    (row.Longitude, row.Latitude), ha='center', va='center',
                    fontsize=9, bbox=dict(facecolor='white', alpha=.85, edgecolor='none'))
    file_name = '01_choropleth_map.png'
else:
    # Equal-size tiles demonstrate colour encoding, not real geography.
    for i, name in enumerate(['Brunei-Muara', 'Belait', 'Tutong', 'Temburong']):
        x, y = i % 2, 1 - i // 2
        ax.add_patch(Rectangle((x+.02,y+.02), .96,.96, facecolor=colors[name], edgecolor='0.4'))
        txt = 'white' if norm(rate[name]) > .6 else 'black'
        ax.text(x+.5,y+.5,f'{name}\n{rate[name]:.0f}',ha='center',va='center',color=txt,fontsize=15)
    ax.set(xlim=(0,2), ylim=(0,2), aspect='equal')
    ax.axis('off')
    ax.set_title('Choropleth concept: district-rate tiles\nSchematic only — not a geographic boundary map')
    file_name = '01_choropleth_schematic.png'
fig.colorbar(ScalarMappable(norm=norm,cmap=cmap), ax=ax, shrink=.8, label='Requests per 1,000 residents')
fig.text(.5,.01,'All demand and population values are synthetic.',ha='center',fontsize=9)
for old_name in ('01_choropleth_map.png', '01_choropleth_schematic.png'):
    if old_name != file_name:
        (OUT / old_name).unlink(missing_ok=True)
save(fig,file_name)

# 2. POINT MAP: constant marker size, type encoded by symbol.
fig, ax = plt.subplots(figsize=(10,6))
if boundaries:
    draw_boundaries(ax)
for marker, (kind, group) in zip(['o','s','^'], centres.groupby('Centre_Type')):
    ax.scatter(group['Longitude'],group['Latitude'],s=65,marker=marker,label=kind,zorder=3)
for row in centres.itertuples(index=False):
    ax.annotate(row.Centre_ID,(row.Longitude,row.Latitude),xytext=(5,5),textcoords='offset points',fontsize=9)
geographic_axes(ax)
ax.set_title('Point map: fictional service-centre locations' + ('' if boundaries else '\nCoordinate-only view (no basemap)'))
ax.legend(loc='best',title='Centre type')
fig.text(.5,.01,'Illustrative locations; not actual facilities.',ha='center',fontsize=9)
save(fig,'02_point_map.png')

# 3. PROPORTIONAL-SYMBOL MAP: scatter s is area in points squared.
fig, ax = plt.subplots(figsize=(10,6))
if boundaries:
    draw_boundaries(ax)
scale = 4
ax.scatter(centres['Longitude'],centres['Latitude'],s=scale*centres['Weekly_Visits'],alpha=.55,edgecolors='0.3',zorder=3)
for row in centres.itertuples(index=False):
    ax.annotate(row.Centre_ID,(row.Longitude,row.Latitude),xytext=(5,5),textcoords='offset points',fontsize=9)
for value in [31,115,185]:
    ax.scatter([],[],s=scale*value,alpha=.55,edgecolors='0.3',label=str(value))
geographic_axes(ax)
ax.set_title('Proportional-symbol map: weekly visits' + ('' if boundaries else '\nCoordinate-only view (no basemap)'))
ax.legend(title='Weekly visits (circle area)',loc='best',labelspacing=1.6)
fig.text(.5,.01,'Illustrative service-centre locations and synthetic visits.',ha='center',fontsize=9)
save(fig,'03_proportional_symbol_map.png')


# 4–6. HIERARCHICAL VISUALIZATIONS (original Plotly approach).
hierarchy = pd.read_excel(workbook, sheet_name='Hierarchy Data')
edges = pd.read_excel(workbook, sheet_name='Hierarchy Edges')


def save_chart(fig, filename):
    fig.update_layout(template="plotly_white", font_size=14)
    # Embed the JavaScript so the charts work offline.
    fig.write_html(str(OUT / filename), include_plotlyjs=True)
    print("Saved:", OUT / filename)

# ------------------------------------------------------------
# 5. TREEMAP: nested rectangles sized by student count.
# ------------------------------------------------------------
levels = ["University", "Faculty", "Programme", "Year_Level"]
treemap = px.treemap(
    hierarchy, path=levels, values="Student_Count",
    title="Student enrolment by faculty, programme and year (synthetic)",
)
# Keep the full hierarchy visible initially; click a branch to zoom in.
treemap.update_traces(textinfo="label+value")
save_chart(treemap, "04_treemap.html")

# ------------------------------------------------------------
# 6. SUNBURST: concentric rings show the same hierarchy.
# ------------------------------------------------------------
sunburst = px.sunburst(
    hierarchy, path=levels, values="Student_Count",
    title="Student enrolment across hierarchy levels (synthetic)",
)
sunburst.update_traces(textinfo="label+value")
save_chart(sunburst, "05_sunburst.html")

# ------------------------------------------------------------
# 7. NODE-LINK TREE: show parent-child structure, not quantities.
# Read the 27 links and assign each leaf a horizontal position.
# Parents sit above the midpoint of their children.
# ------------------------------------------------------------
children = {}
labels = {}
for row in edges.itertuples(index=False):
    children.setdefault(row.Parent_ID, []).append(row.Child_ID)
    labels[row.Parent_ID] = row.Parent_Label
    labels[row.Child_ID] = row.Child_Label

root = next(iter(set(edges["Parent_ID"]) - set(edges["Child_ID"])))
positions = {}
next_leaf = 0


def place_node(node, depth=0):
    global next_leaf
    child_nodes = children.get(node, [])
    if not child_nodes:
        x = next_leaf
        next_leaf += 1
    else:
        child_x = [place_node(child, depth + 1) for child in child_nodes]
        x = sum(child_x) / len(child_x)
    positions[node] = (x, -depth)
    return x


place_node(root)
edge_x, edge_y = [], []
for row in edges.itertuples(index=False):
    x1, y1 = positions[row.Parent_ID]
    x2, y2 = positions[row.Child_ID]
    edge_x.extend([x1, x2, None])
    edge_y.extend([y1, y2, None])

# Draw connecting lines, then the labelled nodes.
tree = go.Figure()
tree.add_trace(go.Scatter(x=edge_x, y=edge_y, mode="lines", hoverinfo="skip", showlegend=False))
nodes = list(positions)
tree.add_trace(go.Scatter(
    x=[positions[n][0] for n in nodes],
    y=[positions[n][1] for n in nodes],
    mode="markers+text",
    text=[labels[n].replace(" ", "<br>") if len(labels[n]) > 11 else labels[n] for n in nodes],
    textposition="top center",
    textfont=dict(size=12),
    marker=dict(size=11),
    customdata=nodes,
    hovertemplate="%{customdata}<extra></extra>",
    showlegend=False,
))
tree.update_layout(
    title="University hierarchy: parent-child relationships",
    height=680, width=1350,
    xaxis=dict(visible=False, range=[-0.8, next_leaf - 0.2]),
    yaxis=dict(visible=False, range=[-3.4, 0.6]),
    margin=dict(l=40, r=40, t=80, b=30),
)
save_chart(tree, "06_node_link_tree.html")

print("\nEnrolment by faculty:")
print(hierarchy.groupby("Faculty")["Student_Count"].sum().to_string())
print("Total students:", hierarchy["Student_Count"].sum())
print("Parent-child links:", len(edges))

print("All numerical values and centre locations are synthetic.")

# A local overview page provides convenient access to the six outputs.
items = [
    (file_name, "1. Choropleth" if boundaries else "1. Choropleth concept (schematic only)"),
    ("02_point_map.png", "2. Point map"),
    ("03_proportional_symbol_map.png", "3. Proportional-symbol map"),
    ("04_treemap.html", "4. Treemap"),
    ("05_sunburst.html", "5. Sunburst chart"),
    ("06_node_link_tree.html", "6. Node-link tree"),
]
links = "\n".join(f'<li><a href="chapter10_visualizations/{name}">{label}</a></li>' for name, label in items)
notice = "Actual local district boundaries loaded." if boundaries else "No district boundary file: the choropleth is a schematic, and the point-based maps use coordinates only."
(BASE / "Open_Visualizations.html").write_text(
    '<!doctype html><html lang="en"><meta charset="utf-8"><title>TD2310 Chapter 10</title>'
    '<body style="font:18px Arial;max-width:800px;margin:40px auto;padding:20px">'
    '<h1>TD2310 Chapter 10</h1><p>Six visualization demonstrations — synthetic data.</p>'
    f'<p>{notice}</p><ol style="line-height:2">{links}</ol></body></html>',
    encoding="utf-8",
)
print("\nAll six demonstrations generated in:", OUT)
print("Open Open_Visualizations.html to access them from one page.")
