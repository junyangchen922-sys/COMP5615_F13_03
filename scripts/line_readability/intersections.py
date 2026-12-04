from freeze import *
from pose_phase0.metrics import poly
from vtkmodules.vtkFiltersModeling import vtkCollisionDetectionFilter
from vtkmodules.vtkCommonMath import vtkMatrix4x4
from vtkmodules.util.numpy_support import vtk_to_numpy
from scipy.spatial import cKDTree

D = dict(np.load(P / "frontmost.npz"))
labels = np.array(read(P / "face-labels.json"))
e = read(P / "boundary-samples.json")
report = {}
allpoints = []
for pair in [
    ("right:middle", "right:ring"),
    ("right:pinky", "right:ring"),
    ("left:index", "right:index"),
]:
    ids = [np.flatnonzero(labels == p) for p in pair]
    v = D["vertices"]
    f = D["faces"]
    flt = vtkCollisionDetectionFilter()
    for i in [0, 1]:
        flt.SetInputData(i, poly(v, f[ids[i]]))
        m = vtkMatrix4x4()
        m.Identity()
        flt.SetMatrix(i, m)
    flt.SetCollisionModeToAllContacts()
    flt.SetBoxTolerance(0)
    flt.SetCellTolerance(0)
    flt.Update()
    mesh = flt.GetContactsOutput()
    pts = vtk_to_numpy(mesh.GetPoints().GetData()) if mesh.GetNumberOfPoints() else np.empty((0, 3))
    inp = np.load(P / "input.npz")
    q = (
        lr._project_vertices(
            pts, inp["origin"], inp["right"], inp["up"], float(inp["scale"]), (256, 160)
        )
        if len(pts)
        else np.empty((0, 2))
    )
    report["/".join(pair)] = {
        "contact_segments": int(flt.GetNumberOfContacts()),
        "projected_points": q.tolist(),
    }
    allpoints.extend(q.tolist())
    for kind in ["visible-occlusion", "contact-or-intersection-unknown"]:
        samples = np.array(
            [
                (np.array(r["a"]) + r["b"]) / 2
                for r in e
                if r["pair"] == list(pair) and r["kind"] == kind
            ]
        )
        ds = cKDTree(q).query(samples)[0] if len(q) and len(samples) else np.array([])
        print(
            pair,
            kind,
            "intersection proximity SVG",
            np.percentile(ds, [0, 50, 100]) if len(ds) else "none",
            flush=True,
        )
(P / "actual-intersections.json").write_text(json.dumps(report, indent=2), encoding="utf8")
im = cv2.imread(str(ROOT / "output/pose-depth-illustration/real/E_05/render-only/shaded.png"))
for q in allpoints:
    cv2.circle(im, tuple(np.rint(np.array(q) * 2).astype(int)), 2, (0, 0, 220), -1)
cv2.imwrite(str(P / "intersection-locations.png"), im)
