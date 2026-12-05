// WASL 3D, video helpers on top of scene.js (reads window.__scene, changes nothing inside it):
// - "Orbit": a slow auto-orbit around the current target, for smooth aerial B-roll; any drag stops it.
// - Today <-> Proposed cross-fades over ~600 ms instead of popping.
(() => {
  const wait = () => (window.__scene ? init(window.__scene) : setTimeout(wait, 100));
  wait();

  function init(S) {
    const { renderer, scene, camera, controls } = S;
    const canvas = renderer.domElement;
    const bar = document.querySelector(".bar");

    // ---- orbit
    const orbit = document.createElement("button");
    orbit.id = "b-orbit"; orbit.type = "button"; orbit.textContent = "Orbit";
    orbit.title = "Slow automatic orbit (drag to stop)";
    const meas = document.getElementById("b-meas");
    bar && (meas ? meas.before(orbit) : bar.appendChild(orbit));
    const setOrbit = (on) => {
      controls.autoRotate = on; controls.autoRotateSpeed = 0.7;
      orbit.classList.toggle("on", on);
    };
    orbit.onclick = () => setOrbit(!controls.autoRotate);
    canvas.addEventListener("pointerdown", () => setOrbit(false));
    canvas.addEventListener("wheel", () => setOrbit(false), { passive: true });
    if (new URLSearchParams(location.search).has("orbit")) setOrbit(true);

    // ---- cross-fade
    const ghost = document.createElement("img");
    ghost.alt = ""; ghost.className = "xfade";
    Object.assign(ghost.style, { position: "absolute", inset: "0", width: "100%", height: "100%", pointerEvents: "none",
                                 opacity: "0", transition: "none", zIndex: "1" });
    canvas.after(ghost);
    const snap = () => {
      renderer.render(scene, camera);                       // drawing buffer is valid until this task ends
      ghost.src = canvas.toDataURL("image/jpeg", 0.92);
      ghost.style.transition = "none"; ghost.style.opacity = "1";
      void ghost.offsetWidth;                               // commit opacity 1 before the transition starts
      setTimeout(() => { ghost.style.transition = "opacity 650ms ease"; ghost.style.opacity = "0"; }, 30);
    };
    for (const id of ["b-today", "b-prop"]) {
      const b = document.getElementById(id);
      b && b.addEventListener("click", () => { if (!b.classList.contains("on")) snap(); }, true);
    }
  }
})();
