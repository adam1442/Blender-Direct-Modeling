const rows: string[][] = [["PLN-001", "Construction plane: world XY", "done", "CI-U, CI-B"], ["PLN-002", "Construction plane: world XZ", "done", "CI-U, CI-B"], ["PLN-003", "Construction plane: world YZ", "done", "CI-U (maths); tool not clicked"], ["PLN-004", "Construction plane: from a flat face", "done", "CI-B (selection injected); not clicked"], ["PLN-005", "Construction plane: 3 points", "done", "CI-U, CI-B, SIM-L"], ["PLN-006", "Look at the plane (Shift+V)", "partial: result not asserted", "SIM-L (key pressed only)"], ["PLN-007", "Plane grid on/off (Shift+G); grid snap follows the plane", "partial: snapping on non-XY planes not asserted", "CI-B, SIM-L (switch)"], ["SKT-001", "Line", "done", "CI-U, CI-B, SIM-L"], ["SKT-002", "Polyline", "done", "CI-U, CI-B, SIM-L"], ["SKT-003", "Rectangle, corner", "done", "CI-U, CI-B, SIM-L"], ["SKT-004", "Rectangle, center", "done", "CI-U, CI-B, SIM-L"], ["SKT-005", "Rectangle, 3-point", "done", "CI-U, CI-B, SIM-L"], ["SKT-006", "Circle, center", "done", "CI-U, CI-B, SIM-L"], ["SKT-007", "Circle, 2-point", "done", "CI-U, CI-B, SIM-L"], ["SKT-008", "Circle, 3-point", "done", "CI-U, CI-B, SIM-L"], ["SKT-009", "Arc, center", "done", "CI-U, CI-B, SIM-L"], ["SKT-009B", "Arc, 3-point", "done", "CI-U, CI-B, SIM-L"], ["SKT-009C", "Arc, tangent", "done", "CI-U, CI-B, SIM-L"], ["SKT-010", "Ellipse", "done", "CI-U, CI-B, SIM-L"], ["SKT-011", "Polygon (inside/around circle)", "done; the around-circle button not clicked", "CI-U, CI-B, SIM-L"], ["SKT-012", "Slot", "done", "CI-U, CI-B, SIM-L"], ["SKT-013", "Spline, through points", "done", "CI-U, CI-B, SIM-L"], ["SKT-014", "Spline, control points", "done", "CI-U, CI-B, SIM-L"], ["CRV-001", "Trim", "done", "CI-U, CI-B, SIM-L"], ["CRV-002", "Extend (lines, arcs, elliptic arcs)", "done", "CI-U, CI-B, SIM-L"], ["CRV-003", "Offset curve", "done; round-corner option not tested", "CI-U, CI-B, SIM-L"], ["CRV-004", "Curve fillet (lines and arcs)", "done", "CI-U, CI-B, SIM-L"], ["CRV-005", "Curve chamfer", "done", "CI-U, CI-B, SIM-L"], ["CRV-006", "Join", "done", "CI-U, CI-B, SIM-L"], ["CRV-007", "Explode", "done", "CI-U, CI-B, SIM-L"], ["CRV-008", "Construction geometry toggle", "done; dashed drawing not inspected", "CI-B"], ["CRV-009", "Spline point editing", "partial: move points only (no add/delete)", "CI-U, CI-B, SIM-L"], ["-", "Live dimensions, typed and locked while drawing", "done", "CI-U, SIM-L (width/height; others unit-tested)"], ["-", "Closed-region detection with holes, selectable faces", "done", "CI-U, CI-B, SIM-L"], ["-", "Extrude a region face into a new solid (part of SLD-001)", "done", "CI-U, CI-B, SIM-L"]];
const checks: string[] = ["Install the zip from CI, open the 3D View, press Direct Modeling. Press Numpad 7 for top view.", "Shift+R, click, move: type 4, Tab, type 3, Enter. A 4 x 3 rectangle with a grey face appears.", "C, click inside the rectangle, move, click: the face now has a hole. Ctrl+Z removes circle and hole together.", "L, draw a line across the rectangle: two faces. Press 3, click one, E, type 2, Enter: a solid appears.", "T, click a line piece past a crossing (it turns red), Enter. Shift+T, click near a short end to extend it.", "4, click the rectangle, Shift+O, move outside, type 0.5, Enter. Then Shift+B, type 0.3, Enter.", "1, click one corner, Alt+B, type 0.3, Enter: only that corner is chamfered.", "Shift+S, click 4 points, Enter. Toolbar Curve > Edit Spline, drag a point, Enter.", "Alt+J explodes a selected curve; select all pieces, J joins them.", "Toolbar Plane > World XZ, draw a circle; Shift+V looks straight at it. Select a flat face of a solid, Plane > From Face, draw on it.", "Select a curve, Shift+X: dashed pink, and it no longer bounds a face.", "Polyline (Shift+L): Backspace removes a point, C closes, right click finishes, Esc leaves nothing.", "Save, close, reopen: curves, faces and the active plane are still there."];
const repo = "https://github.com/adam1442/Blender-Direct-Modeling";
const cell = "border border-slate-700 px-2 py-1 align-top";
export default function App() {
  return (
    <main className="min-h-screen bg-slate-950 p-6 text-slate-200">
      <div className="mx-auto max-w-5xl space-y-6">
        <h1 className="text-2xl font-bold text-teal-300">Blender Direct Modeling: Phase 4, sketching and curves</h1>
        <p>Construction planes, sketch tools with live dimensions, curve editing and automatic region faces. All Phase 4 items are implemented; a few are partial (see table).</p>
        <p className="space-x-4 text-teal-400 underline">
          <a href={repo}>Repository</a><a href={repo + "/actions"}>Actions (CI)</a><a href={repo + "/releases"}>Releases (none yet)</a>
        </p>
        <h2 className="text-xl font-semibold">Test results</h2>
        <ul className="list-disc pl-6">
          <li>216 unit tests passed (kernel and dimension logic).</li>
          <li>Headless Blender 5.3.1 tests passed on Linux; Windows CI passed on the main feature commit e7c26bb. Check Actions for the latest commit.</li>
          <li>Simulated mouse and keyboard tests passed in windowed Blender on Linux (software GL, not in CI).</li>
          <li className="text-amber-300">Untested: Windows with a real GPU and real hands.</li>
        </ul>
        <h2 className="text-xl font-semibold">Feature status</h2>
        <p className="text-sm text-slate-400">CI-U unit, CI-B headless Blender, SIM-L simulated input on Linux.</p>
        <div className="overflow-x-auto"><table className="w-full text-sm"><tbody>
          {rows.map((r, i) => <tr key={i}>{r.map((v, j) => <td key={j} className={cell}>{v}</td>)}</tr>)}
        </tbody></table></div>
        <h2 className="text-xl font-semibold">Manual test checklist</h2>
        <ol className="space-y-2">{checks.map((t, i) => <li key={i}><label className="flex gap-2"><input type="checkbox" />{i + 1}. {t}</label></li>)}</ol>
      </div>
    </main>
  );
}
