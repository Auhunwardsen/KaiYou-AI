# NOCA synthetic transcript fixture

The fixture renders a fabricated audio-file table before and after its first streamed row using KaiYou's transcript renderer.
From the checkout root, run `python dev/evaluations/noca/fixture.py --check` for exact text verification without Tk.
For visual review, start a local desktop or offline VM with Python and Tk, then run `python dev/evaluations/noca/fixture.py` from the checkout.
The viewer places wide and narrow layouts side by side. The narrow view shows the header before the first row and a labeled card afterward.
Use synthetic data only. Leave network access, account sign-in, shared drives, and clipboard sharing disabled in the VM.
The fixture opens a local read-only text viewer and performs no NOCA actions or capture.
