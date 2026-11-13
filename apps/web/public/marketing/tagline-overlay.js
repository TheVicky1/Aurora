                                                          

                                       
                                                                  
 

export function createTaglineOverlayController()                       {
  const container = document.getElementById("hero-tagline-overlay");
  const line1 = document.getElementById("hero-tagline-line-1");
  const line2 = document.getElementById("hero-tagline-line-2");
  const entry = container?.querySelector             (".hero-entry");

  let prevVisible = false;
  let prevLine1Op = "";
  let prevLine1Tr = "";
  let prevLine1Fl = "";
  let prevLine2Op = "";
  let prevLine2Tr = "";
  let prevLine2Fl = "";
  let prevEntryOp = "";
  let prevEntryVis = "";

  return {
    update(state                    , reducedMotion         )       {
      if (!container || !line1 || !line2) {
        return;
      }

      if (!state.containerVisible) {
        if (prevVisible) {
          container.style.visibility = "hidden";
          container.style.opacity = "0";
          prevVisible = false;
        }
        return;
      }

      if (!prevVisible) {
        container.style.visibility = "visible";
        container.style.opacity = "1";
        prevVisible = true;
      }

      // The new entry follows the approved second-line reveal, without changing its timing.
      if (entry) {
        const op = state.line2Opacity.toFixed(3);
        const vis = state.line2Opacity > 0.02 ? "inherit" : "hidden";
        if (op !== prevEntryOp) {
          entry.style.opacity = op;
          prevEntryOp = op;
        }
        if (vis !== prevEntryVis) {
          entry.style.visibility = vis;
          prevEntryVis = vis;
        }
      }

      if (reducedMotion) {
        const l1Op = state.line1Opacity.toFixed(3);
        if (l1Op !== prevLine1Op) {
          line1.style.opacity = l1Op;
          line1.style.transform = "none";
          line1.style.filter = "none";
          prevLine1Op = l1Op;
        }

        const l2Op = state.line2Opacity.toFixed(3);
        if (l2Op !== prevLine2Op) {
          line2.style.opacity = l2Op;
          line2.style.transform = "none";
          line2.style.filter = "none";
          prevLine2Op = l2Op;
        }
        return;
      }

      const l1Op = state.line1Opacity.toFixed(3);
      const l1Tr = `translate3d(0, ${state.line1TranslateYpx.toFixed(2)}px, 0)`;
      const l1Fl = state.line1BlurPx > 0.08 ? `blur(${state.line1BlurPx.toFixed(2)}px)` : "none";

      if (l1Op !== prevLine1Op) {
        line1.style.opacity = l1Op;
        prevLine1Op = l1Op;
      }
      if (l1Tr !== prevLine1Tr) {
        line1.style.transform = l1Tr;
        prevLine1Tr = l1Tr;
      }
      if (l1Fl !== prevLine1Fl) {
        line1.style.filter = l1Fl;
        prevLine1Fl = l1Fl;
      }

      const l2Op = state.line2Opacity.toFixed(3);
      const l2Tr = `translate3d(0, ${state.line2TranslateYpx.toFixed(2)}px, 0)`;
      const l2Fl = state.line2BlurPx > 0.08 ? `blur(${state.line2BlurPx.toFixed(2)}px)` : "none";

      if (l2Op !== prevLine2Op) {
        line2.style.opacity = l2Op;
        prevLine2Op = l2Op;
      }
      if (l2Tr !== prevLine2Tr) {
        line2.style.transform = l2Tr;
        prevLine2Tr = l2Tr;
      }
      if (l2Fl !== prevLine2Fl) {
        line2.style.filter = l2Fl;
        prevLine2Fl = l2Fl;
      }
    }
  };
}

