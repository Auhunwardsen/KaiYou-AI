"""Studio tab widgets, background refresh, and status presentation."""

import json
import threading
import tkinter as tk
from tkinter import ttk


class StudioPanel(tk.Frame):
    """Read-only overview of installed tools, leases, plans, and recipes."""

    def __init__(self, parent, results, *, colors, card, table, label, age_label):
        super().__init__(parent, bg=colors["BG"])
        self.q = results
        self.colors = colors
        self.age_label = age_label
        self._refreshing = False
        self._closed = False
        self._details_width = None

        head = tk.Frame(self, bg=colors["BG"])
        head.pack(fill="x", pady=(0, 10))
        self.refresh_button = ttk.Button(head, text="Refresh", command=self.refresh, takefocus=True)
        self.refresh_button.pack(side="left")
        self.details_button = ttk.Button(head, text="Hide plans and recipes", command=self._toggle_details,
                                         takefocus=True)
        self.details_button.pack(side="left", padx=(8, 0))
        for button in (self.refresh_button, self.details_button):
            button.bind("<Return>", lambda event: event.widget.invoke())

        self.panes = tk.PanedWindow(self, orient="horizontal", bg=colors["BG"], borderwidth=0,
                                   sashwidth=8, sashrelief="raised", opaqueresize=True)
        self.panes.pack(fill="both", expand=True)

        tools_card, tools_body = card(self.panes, "Tools (headless)")
        self.panes.add(tools_card, minsize=130, stretch="always")
        self.studio_tools = table(tools_body, [("tool", "Tool", 110), ("state", "Found", 60),
                                                     ("where", "Where", 230)], 6)
        self.studio_tools.tag_configure("found", foreground=self.colors["GOOD"])
        self.studio_tools.tag_configure("missing", foreground=self.colors["MUTED"])
        self.studio_tools_message = label(tools_body, "Checking tools...", 10, self.colors["MUTED"])
        self.studio_tools_message.pack(fill="x", pady=(8, 0))

        right = self.details = tk.Frame(self.panes, bg=self.colors["BG"])

        leases_card, leases_body = card(right, "Slices and plans")
        leases_card.pack(fill="both", expand=True, pady=(0, 10))
        self.studio_leases = table(leases_body, [("state", "State", 90), ("what", "What", 210),
                                                       ("when", "When", 90)], 5)
        for state, colour in (("held", self.colors["ACCENT"]), ("released", self.colors["MUTED"]),
                              ("refused", self.colors["BAD"]), ("deferred", self.colors["MUTED"]),
                              ("running", self.colors["ACCENT"]), ("done", self.colors["GOOD"]),
                              ("failed", self.colors["BAD"]), ("queued", self.colors["MUTED"])):
            self.studio_leases.tag_configure(state, foreground=colour)
        self.studio_leases_message = label(leases_body, "Nothing leased or planned yet.", 10,
                                                 self.colors["MUTED"])
        self.studio_leases_message.pack(fill="x", pady=(8, 0))

        recipes_card, recipes_body = card(right, "Recipes and remembered answers")
        recipes_card.pack(fill="both", expand=True)
        self.studio_recipes = table(recipes_body, [("what", "Recipe or answer", 220), ("uses", "Used", 70),
                                                         ("when", "Steps", 70)], 4)
        self.studio_recipes_message = label(recipes_body, "No recipes yet.", 10, self.colors["MUTED"])
        self.studio_recipes_message.pack(fill="x", pady=(8, 0))

        self.panes.add(self.details, minsize=130, stretch="always")

    def _toggle_details(self):
        if str(self.details) in map(str, self.panes.panes()):
            self._details_width = self.details.winfo_width()
            self.panes.forget(self.details)
            self.details_button.configure(text="Show plans and recipes")
        else:
            self.panes.add(self.details, minsize=130, stretch="never", width=self._details_width)
            self.details_button.configure(text="Hide plans and recipes")

    def refresh(self):
        """Start one Studio refresh and return immediately to Tk."""
        if self._closed or self._refreshing:
            return
        self._refreshing = True
        self.studio_tools_message.configure(text="Checking tools...")

        def work():
            try:
                result = ("studio", self._read_studio(), None)
            except Exception as exc:
                result = ("studio", None, type(exc).__name__)
            if not self._closed:
                self.q.put(result)

        try:
            threading.Thread(target=work, daemon=True).start()
        except RuntimeError as exc:
            self._refreshing = False
            self.studio_tools_message.configure(
                text=f"Studio could not be read ({type(exc).__name__})."
            )

    def finish(self, snapshot, error):
        self._refreshing = False
        if self._closed:
            return
        if error is None:
            try:
                self._fill_studio(*snapshot)
            except Exception as exc:
                error = type(exc).__name__
        if error is not None:
            self.studio_tools_message.configure(text=f"Studio could not be read ({error}).")

    def close(self):
        self._closed = True

    @staticmethod
    def _read_studio():
        from kaiyou import hardware_layer, hexstore, recipes, studio_bridge

        store = hexstore.shared_store()
        infos = studio_bridge.detect_all(probe=False)
        routes = hardware_layer.recent_routes(store=store, limit=8)
        plan_rows, memo = [], 0
        try:
            records = store.records_with_meta()
        except Exception:
            records = []
        for key, value, info in records:
            if key.startswith("vc:"):
                memo += 1
            elif key.startswith("plan:"):
                try:
                    data = json.loads(value)
                except (ValueError, TypeError):
                    continue
                if isinstance(data, dict):
                    plan_rows.append((data, info))
        plan_rows.sort(key=lambda pair: (pair[1] or {}).get("at") or 0, reverse=True)
        try:
            rows = recipes.all_recipes(store)
        except Exception:
            rows = []
        return infos, routes, plan_rows, rows, memo

    def _fill_studio(self, infos, routes, plan_rows, rows, memo):
        table = self.studio_tools
        table.delete(*table.get_children())
        found = 0
        for info in infos:
            found += 1 if info.found else 0
            table.insert("", "end", values=(info.title, "yes" if info.found else "no",
                                            info.path or f"{len(info.looked_in)} place(s) looked in"),
                         tags=("found" if info.found else "missing",))
        self.studio_tools_message.configure(
            text=f"{found} of {len(infos)} tools found. A missing tool is reported with where it was looked for.")

        # --- leases and plans
        leases = self.studio_leases
        leases.delete(*leases.get_children())
        for route in routes:
            state = str(route.get("status") or route.get("state") or "?")
            device = route.get("device") or {}
            what = route.get("what") or route.get("label") or route.get("tool") or "-"
            if isinstance(device, dict):
                what = f"{what} · {device.get('cores', '?')}c/{device.get('ram_mb', '?')}MB"
            leases.insert("", "end", values=(state, what, self.age_label(route.get("at") or 0)), tags=(state,))
        for data, info in plan_rows[:6]:
            steps = data.get("steps") or []
            leases.insert("", "end", values=(data.get("status") or "?",
                                             data.get("title") or "plan",
                                             f"{sum(1 for s in steps if s.get('status') == 'done')}/{len(steps)}"),
                         tags=(data.get("status") or "",))
        held = sum(1 for r in routes if str(r.get("state") or r.get("status")) == "held")
        self.studio_leases_message.configure(
            text="Nothing leased or planned yet." if not routes and not plan_rows else
                 f"{held} slice(s) held now · {len(plan_rows)} plan(s) remembered.")

        # --- recipes and remembered answers
        rec_table = self.studio_recipes
        rec_table.delete(*rec_table.get_children())
        for recipe in rows[:8]:
            rec_table.insert("", "end", values=(recipe.name, f"{recipe.uses}x", f"{len(recipe.steps)} step(s)"))
        self.studio_recipes_message.configure(
            text=("No recipes yet: finish a plan and KaiYou saves the sequence that worked." if not rows
                  else f"{len(rows)} recipe(s) · {memo} remembered answer(s)."))
