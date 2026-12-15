    // The panel window stays on screen after the user clicks into another app, and an
    // animated panel kept the GPU busy the whole time. Once the panel has gone a while
    // without being shown, pointed at or focused, CSS animations pause and
    // requestAnimationFrame loops drop to one frame a second, so a data update that
    // waits on a frame still lands. macOS rarely gives the page focus, so showing the
    // panel and the pointer are what count there.
    (function pauseMotionWhileUnattended() {
      const IDLE_AFTER_MS = 30000;
      const IDLE_FRAME_MS = 1000;
      const nativeRequestFrame = window.requestAnimationFrame.bind(window);
      const nativeCancelFrame = window.cancelAnimationFrame.bind(window);
      const parked = new Map();
      let nextParkedId = -1;
      let flushTimer = 0;
      let idleTimer = 0;
      let idle = false;
      let hovered = false;

      const style = document.createElement("style");
      style.textContent =
        "html.usage-idle *, html.usage-idle *::before, html.usage-idle *::after" +
        " { animation-play-state: paused !important; }";
      document.head.appendChild(style);

      function flushParked() {
        clearTimeout(flushTimer);
        flushTimer = 0;
        const callbacks = [...parked.values()];
        parked.clear();
        callbacks.forEach((callback) => nativeRequestFrame(callback));
      }

      window.requestAnimationFrame = function requestAnimationFrame(callback) {
        if (!idle) return nativeRequestFrame(callback);
        const id = nextParkedId--;
        parked.set(id, callback);
        if (!flushTimer) flushTimer = setTimeout(flushParked, IDLE_FRAME_MS);
        return id;
      };
      window.cancelAnimationFrame = function cancelAnimationFrame(id) {
        if (!parked.delete(id)) nativeCancelFrame(id);
      };

      function setIdle(value) {
        if (idle === value) return;
        idle = value;
        document.documentElement.classList.toggle("usage-idle", value);
        if (!value) flushParked();
      }

      function restartIdleTimer() {
        clearTimeout(idleTimer);
        idleTimer =
          hovered || document.hasFocus() ? 0 : setTimeout(() => setIdle(true), IDLE_AFTER_MS);
      }

      function attend() {
        setIdle(false);
        restartIdleTimer();
      }

      function pointerIn() {
        if (hovered && !idle) return;
        hovered = true;
        attend();
      }

      document.addEventListener("mousemove", pointerIn, { passive: true });
      document.addEventListener("mouseover", pointerIn, { passive: true });
      document.documentElement.addEventListener("mouseleave", () => {
        hovered = false;
        restartIdleTimer();
      });
      document.addEventListener("visibilitychange", () => {
        if (!document.hidden) attend();
      });
      window.addEventListener("focus", attend);
      // Clicking into another app moves the pointer there too; mousemove brings it back.
      window.addEventListener("blur", () => {
        hovered = false;
        restartIdleTimer();
      });
      attend();
    })();
