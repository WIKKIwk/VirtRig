// Minimal unmodified Node-RED runtime settings for VirtRig compatibility tests.
module.exports = {
    uiHost: "127.0.0.1",
    httpAdminRoot: "/admin",
    httpNodeRoot: "/",
    credentialSecret: false,
    telemetry: { enabled: false },
    diagnostics: { enabled: false },
    editorTheme: { tours: false },
    logging: {
        console: {
            level: "info",
            metrics: false,
            audit: false
        }
    },
    serialReconnectTime: 1000
};
