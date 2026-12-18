"""An optional local command. Copy this file to your profile's plugins folder."""
def bars(args, ctx):
    try:
        bpm, count = map(int, args.split())
        if bpm < 1 or count < 1:
            raise ValueError
    except ValueError:
        return "Enter tempo and bars, for example /bartime 120 8"
    return f"{count} bars of 4/4 at {bpm} BPM take {count * 240 / bpm:.2f} seconds."


COMMANDS = {"bartime": {"usage": "/bartime <bpm> <bars>",
                        "desc": "Calculate the duration of a 4/4 loop", "run": bars}}
