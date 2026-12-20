"""Activity tab scheduling and Tk updates for the main KaiYou window."""
import time


class ActivityPanelMixin:
    """Use the host window's worker queue and Tk widgets. No separate threads."""

    def refresh_activity(self):
        """Live feed; polls every 3 s only while the Activity tab is visible."""
        if self._closed:
            return
        if self._act_job:
            self.root.after_cancel(self._act_job)
            self._act_job = None
        if self.kind != "activity":
            return
        self._act_job = self.root.after(3000, self.refresh_activity)
        if self._act_pending or not self.sidebar_on or not self.root.winfo_viewable():
            return
        fn = getattr(self.svc, "activity", None)
        if not callable(fn):
            self._fill_activity([])
            return
        if not self.act_text.get("1.0", "end-1c").strip():
            self._act_note("Loading activity…")
        self._act_pending = True
        self.bg(fn, 100, then=self._activity_done, err=lambda e: self._activity_done([], failed=True))

    def _activity_done(self, rows, failed=False):
        self._act_pending = False
        if self._closed or self.kind != "activity" or not self.sidebar_on or not self.root.winfo_viewable():
            return
        if failed:
            self._act_note("Couldn't load activity. It retries while this tab is open.")
        else:
            self._fill_activity(rows)

    def _act_note(self, text):
        t = self.act_text
        t.configure(state="normal")
        t.delete("1.0", "end")
        t.insert("end", text, "time")
        t.configure(state="disabled")

    def _fill_activity(self, rows):
        t = self.act_text
        y = t.yview()[0]
        t.configure(state="normal")
        t.delete("1.0", "end")
        if not rows:
            t.insert("end", "Nothing yet. KaiYou's background learning and tasks show up here.", "time")
        for r in rows or []:
            ts = r.get("time")
            if isinstance(ts, (int, float)):
                ts = time.strftime("%H:%M:%S", time.localtime(ts))
            t.insert("end", f"{ts or ''}  ", "time", f"{r.get('source') or ''}  ", "src",
                     f"{r.get('text') or ''}\n", ())
        t.configure(state="disabled")
        t.yview_moveto(y)
