const SIGAABrowserSync = require('./sigaa_browser_sync');

// Test the browser automation
async function testBrowserSync() {
    const sync = new SIGAABrowserSync();

    // For testing, we'll use environment variables or prompt for credentials
    const username = process.env.SIGAA_USERNAME || 'joao.tavares';
    const password = process.env.SIGAA_PASSWORD || 'Xbox@2024';

    console.log('Starting browser-based SIGAA sync test...');
    console.log('Note: This will attempt to login to SIGAA. Make sure credentials are set.');

    try {
        await sync.syncAllCourses(username, password);
    } catch (error) {
        console.error('Test failed:', error.message);
        // Don't exit with error for testing purposes
    }
}

if (require.main === module) {
    testBrowserSync().catch(console.error);
}