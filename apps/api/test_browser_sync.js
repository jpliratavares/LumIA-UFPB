// Test the browser automation
async function testBrowserSync() {
    const live = process.env.SIGAA_BROWSER_SYNC_LIVE === 'true';
    const username = process.env.SIGAA_USERNAME;
    const password = process.env.SIGAA_PASSWORD;
    const SIGAABrowserSync = require('./sigaa_browser_sync');
    const sync = new SIGAABrowserSync();

    if (!live) {
        console.log('SIGAA browser sync smoke test passed.');
        console.log('Live SIGAA login skipped. Set SIGAA_BROWSER_SYNC_LIVE=true with SIGAA_USERNAME and SIGAA_PASSWORD to run it.');
        return;
    }

    if (!username || !password) {
        throw new Error('SIGAA_USERNAME and SIGAA_PASSWORD are required when SIGAA_BROWSER_SYNC_LIVE=true.');
    }

    console.log('Starting browser-based SIGAA sync live test...');

    try {
        await sync.syncAllCourses(username, password);
    } catch (error) {
        console.error('Test failed:', error.message);
        throw error;
    }
}

if (require.main === module) {
    testBrowserSync().catch(error => {
        console.error(error);
        process.exitCode = 1;
    });
}
