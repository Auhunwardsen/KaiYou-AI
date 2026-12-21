# Desktop UI
This package separates event scheduling from widget construction.
The main window enters through `KaiYouWindow._poll` in `gui.py`.
`event_pump.py` takes queued worker messages in arrival order.
`transcript.py` converts Markdown to tagged segments and click actions without Tk.
The window owns dispatch, transcript widgets and shutdown.
Each turn yields to Tk so input and repaint events can run.
