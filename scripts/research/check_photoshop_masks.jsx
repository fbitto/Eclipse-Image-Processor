// Photoshop ExtendScript. Pass a test PSB and two new TIFF paths via do javascript.
// Only the test document is edited in memory. Never save changes to the PSB.
function checkMasks(args) {
    if (args.length !== 3) throw Error("Expected PSB, recomposed TIFF and mask-disabled TIFF paths");
    var source = File(args[0]), output = File(args[1]), control = File(args[2]);
    if (!source.exists || !/\.psb$/i.test(source.name)) throw Error("Expected an existing PSB");
    if (output.exists || control.exists || output.fsName === control.fsName ||
        !/\.tif$/i.test(output.name) || !/\.tif$/i.test(control.name)) {
        throw Error("Choose two separate new .tif files");
    }
    var existing = {}, prior = app.documents.length ? app.activeDocument : null;
    for (var i = 0; i < app.documents.length; i++) existing[app.documents[i].id] = true;
    var dialogs = app.displayDialogs, doc = null, info = [], sid = stringIDToTypeID;

    function target() {
        var ref = new ActionReference();
        ref.putEnumerated(sid("layer"), sid("ordinal"), sid("targetEnum"));
        return ref;
    }

    function maskEnabled(enabled) {
        var action = new ActionDescriptor(), settings = new ActionDescriptor();
        action.putReference(sid("null"), target());
        settings.putBoolean(sid("userMaskEnabled"), enabled);
        action.putObject(sid("to"), sid("layer"), settings);
        executeAction(sid("set"), action, DialogModes.NO);
        if (executeActionGet(target()).getBoolean(sid("userMaskEnabled")) !== enabled)
            throw Error("Photoshop did not apply the mask change");
    }

    function render(file) {
        var options = new TiffSaveOptions();
        options.layers = false;
        options.imageCompression = TIFFEncoding.NONE;
        options.embedColorProfile = true;
        var copy = doc.duplicate();
        try {
            copy.flatten();
            copy.saveAs(file, options, true, Extension.LOWERCASE);
        } finally {
            copy.close(SaveOptions.DONOTSAVECHANGES);
        }
    }

    try {
        app.displayDialogs = DialogModes.NO;
        var opened = app.open(source);
        if (existing[opened.id]) throw Error("The test document was already open");
        doc = opened;
        if (doc.bitsPerChannel !== BitsPerChannelType.SIXTEEN || doc.mode !== DocumentMode.RGB)
            throw Error("Expected 16-bit RGB");
        info.push([app.version, doc.width.as("px"), doc.height.as("px"), doc.layers.length].join("\t"));
        var probe = null;
        for (i = doc.layers.length - 1; i >= 0; i--) {
            var layer = doc.layers[i];
            // Read by ID so selecting a hidden layer cannot change its visibility.
            var ref = new ActionReference();
            ref.putIdentifier(sid("layer"), layer.id);
            var desc = executeActionGet(ref);
            var mask = desc.getBoolean(sid("hasUserMask"));
            if (mask && !desc.getBoolean(sid("userMaskEnabled"))) throw Error("Disabled mask on " + layer.name);
            if (mask && layer.visible && layer.opacity > 0) probe = layer;
            info.push([layer.name, layer.blendMode, layer.opacity, layer.visible, mask].join("\t"));
        }
        if (!probe) throw Error("No visible editable layer mask to test");
        doc.activeLayer = probe;
        maskEnabled(false);
        render(control);
        maskEnabled(true);
        render(output);
        info.push("TOGGLED\t" + probe.name);
        return info.join("\n");
    } finally {
        try {
            if (doc) doc.close(SaveOptions.DONOTSAVECHANGES);
            if (prior) app.activeDocument = prior;
        } finally {
            app.displayDialogs = dialogs;
        }
    }
}
try {
    checkMasks(arguments);
} catch (error) {
    "ERROR at line " + error.line + " " + error.message;
}
