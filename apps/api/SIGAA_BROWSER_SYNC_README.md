# SIGAA Browser Sync

This script provides browser automation for SIGAA file downloads when the regular API fails due to AJAX navigation in the SIGAA beta interface.

## Features

- Automated login to SIGAA UFPB
- Course discovery and navigation
- File download from course pages
- Cookie persistence for session management
- Browser sync module available for fallback work

## Usage

### As a standalone script

```bash
SIGAA_USERNAME=your_username SIGAA_PASSWORD=your_password node sigaa_browser_sync.js
```

Credentials are required. The script does not include fallback credentials.

### Smoke test

The npm test only verifies that the browser sync module can be loaded without starting a SIGAA login:

```bash
npm --prefix apps/api test
```

To run the live browser flow explicitly:

```bash
SIGAA_BROWSER_SYNC_LIVE=true SIGAA_USERNAME=your_username SIGAA_PASSWORD=your_password npm --prefix apps/api run test:browser-sync
```

### Regular SIGAA sync

The browser automation fallback in `sigaa_sync.js` is currently disabled in code. When the regular API fails for course files, `sigaa_sync.js` writes debug HTML and continues without launching Puppeteer. Re-enable the fallback only after validating the SIGAA selectors, cookie handoff, and browser executable path in the target environment.

Run the normal sync script for the regular API path:

```bash
SIGAA_PASSWORD=your_password node sigaa_sync.js --user-id=20250104501 --username=your_username --url=https://sigaa.ufpb.br --institution=UFPB
```

## How it works

1. **Login Detection**: Checks if cookies provide valid session, otherwise performs login
2. **Course Discovery**: Parses course links from the student portal using jsfcljs onclick handlers
3. **Course Navigation**: Simulates AJAX form submissions to access individual course pages
4. **File Extraction**: Searches for download links on course pages
5. **File Download**: Downloads files to organized directory structure

## Dependencies

- puppeteer: For browser automation
- fs/path: For file system operations

In Docker, Puppeteer uses the system Chromium installed at `/usr/bin/chromium` through `PUPPETEER_EXECUTABLE_PATH`.

## Troubleshooting

- Ensure cookies are valid (they expire)
- Check network connectivity for downloads
- Browser runs in headless mode by default
- Debug HTML files are saved for troubleshooting

## Integration

The browser sync module exists for fallback work, but `sigaa_sync.js` has that fallback commented out at the moment. The README reflects the current behavior instead of claiming automatic browser fallback is active.
