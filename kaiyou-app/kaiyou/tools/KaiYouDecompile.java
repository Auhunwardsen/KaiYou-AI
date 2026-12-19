// KaiYou: decompile every function of the current program to one C file.
// Used by kaiyou/decompiler.py through Ghidra's headless analyzer:
//   analyzeHeadless <projDir> <projName> -import <file> -scriptPath <kaiyou/tools>
//       -postScript KaiYouDecompile.java <outFile> [maxFunctions=3000] [timeoutSecs=30] -deleteProject
// Only analyze files you own or are permitted to analyze.
//@category KaiYou
//@author KaiYou

import java.io.BufferedWriter;
import java.io.FileOutputStream;
import java.io.OutputStreamWriter;
import java.io.PrintWriter;
import java.nio.charset.StandardCharsets;

import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileOptions;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.decompiler.DecompiledFunction;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionIterator;

public class KaiYouDecompile extends GhidraScript {

    @Override
    public void run() throws Exception {
        String[] args = getScriptArgs();
        String outPath = args.length > 0 ? args[0] : currentProgram.getName() + ".decompiled.c";
        int maxFuncs = 3000;
        int timeout = 30;
        try {
            if (args.length > 1) maxFuncs = Integer.parseInt(args[1]);
            if (args.length > 2) timeout = Integer.parseInt(args[2]);
        } catch (NumberFormatException e) {
            println("KaiYou: bad numeric argument, using defaults");
        }

        DecompInterface ifc = new DecompInterface();
        ifc.setOptions(new DecompileOptions());
        ifc.toggleCCode(true);
        ifc.setSimplificationStyle("decompile");
        if (!ifc.openProgram(currentProgram)) {
            println("KaiYou: decompiler failed to open program: " + ifc.getLastMessage());
            return;
        }

        int done = 0, failed = 0, skipped = 0;
        try (PrintWriter w = new PrintWriter(new BufferedWriter(new OutputStreamWriter(
                new FileOutputStream(outPath), StandardCharsets.UTF_8)))) {
            w.println("// Decompiled by Ghidra (headless) for KaiYou");
            w.println("// Program: " + currentProgram.getName() + "  language: "
                    + currentProgram.getLanguageID() + "  image base: " + currentProgram.getImageBase());
            w.println("// Only analyze files you own or are permitted to analyze.");

            FunctionIterator it = currentProgram.getFunctionManager().getFunctions(true);
            while (it.hasNext()) {
                if (monitor.isCancelled()) {
                    w.println("// cancelled");
                    break;
                }
                Function f = it.next();
                if (f.isExternal() || f.isThunk()) {
                    skipped++;
                    continue;
                }
                if (done + failed >= maxFuncs) {
                    w.println();
                    w.println("// ... stopped after " + maxFuncs + " functions (cap)");
                    break;
                }
                w.println();
                w.println("// ==== " + f.getName() + " @ " + f.getEntryPoint() + " ====");
                DecompileResults res = ifc.decompileFunction(f, timeout, monitor);
                DecompiledFunction df = (res != null && res.decompileCompleted()) ? res.getDecompiledFunction() : null;
                if (df != null) {
                    w.println(df.getC());
                    done++;
                } else {
                    failed++;
                    String why = res == null ? "no result" : res.getErrorMessage();
                    w.println("// decompilation failed: " + (why == null ? "unknown" : why.trim()));
                }
            }
            w.println();
            w.println("// functions decompiled: " + done + ", failed: " + failed + ", thunks/externals skipped: " + skipped);
        } finally {
            ifc.dispose();
        }
        println("KaiYou: wrote " + outPath + " (" + done + " functions, " + failed + " failed)");
    }
}
