    // The panel window stays on screen after the user clicks into another app, and an
    // animated panel kept the GPU busy the whole time. Once the panel has gone a while
    // without being shown, pointed at or focused, CSS animations pause and
    // requestAnimationFrame loops stop. They must stop outright: a loop let through at a
    // low rate reads as a panel that lags (#613). Frames run again briefly when something
    // other than a loop asks for one or the page content changes, so data updates still
    // land. macOS rarely gives the page focus, so showing the panel and the pointer are
    // what count there.
    (function pauseMotionWhileUnattended() {
      const IDLE_AFTER_MS = 300000;
      const UPDATE_FRAMES_MS = 100;
      const REACTION_FRAMES_MS = 6000;
      const nativeRequestFrame = window.requestAnimationFrame.bind(window);
      const nativeCancelFrame = window.cancelAnimationFrame.bind(window);
      const parked = new Map();
      let nextParkedId = -1;
      let framesUntil = 0;
      let inFrame = false;
      let idleTimer = 0;
      let idle = false;
      let hovered = false;
      let live = false;

      const style = document.createElement("style");
      style.textContent =
        "html.usage-idle *, html.usage-idle *::before, html.usage-idle *::after" +
        " { animation-play-state: paused !important; }";
      document.head.appendChild(style);

      function requestNativeFrame(callback) {
        return nativeRequestFrame((time) => {
          inFrame = true;
          try {
            callback(time);
          } finally {
            inFrame = false;
          }
        });
      }

      function flushParked() {
        const callbacks = [...parked.values()];
        parked.clear();
        callbacks.forEach(requestNativeFrame);
      }

      function runFrames(ms) {
        framesUntil = Math.max(framesUntil, performance.now() + ms);
        flushParked();
      }

      // For an animation with an end, so a rest that starts midway lets it finish.
      window.usageRunFrames = runFrames;

      window.requestAnimationFrame = function requestAnimationFrame(callback) {
        // A request from inside a frame is a loop continuing; any other is an update.
        if (idle && !inFrame) runFrames(UPDATE_FRAMES_MS);
        if (!idle || performance.now() < framesUntil) return requestNativeFrame(callback);
        const id = nextParkedId--;
        parked.set(id, callback);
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
          hovered || live || document.hasFocus() ? 0 : setTimeout(() => setIdle(true), IDLE_AFTER_MS);
      }

      function attend() {
        setIdle(false);
        restartIdleTimer();
      }

      // Something the user came to watch, such as a game in progress, keeps the motion
      // running for as long as it lasts; the usual rest starts again once it ends.
      window.usageStayAwake = (on) => {
        if (live === Boolean(on)) return;
        live = Boolean(on);
        if (live) attend();
        else restartIdleTimer();
      };

      function pointerIn() {
        if (hovered && !idle) return;
        hovered = true;
        attend();
      }

      // A scene reacts to work starting or a quota changing, so give it time to settle:
      // a bar stopped halfway would show a different number from the text beside it.
      new MutationObserver((records) => {
        if (!idle) return;
        const reacting = records.some(
          (record) =>
            record.type === "attributes" &&
            record.target.getAttribute(record.attributeName) !== record.oldValue,
        );
        const updated = records.some((record) => record.type === "childList");
        if (reacting) runFrames(REACTION_FRAMES_MS);
        else if (updated) runFrames(UPDATE_FRAMES_MS);
      }).observe(document.body, {
        subtree: true,
        childList: true,
        attributes: true,
        attributeOldValue: true,
        attributeFilter: ["data-activity", "data-critical", "data-percent"],
      });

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
