# SIGAA Browser Sync

This script provides browser automation for SIGAA file downloads when the regular API fails due to AJAX navigation in the SIGAA beta interface.

## Features

- Automated login to SIGAA UFPB
- Course discovery and navigation
- File download from course pages
- Cookie persistence for session management
- Fallback integration with existing sigaa_sync.js

## Usage

### As a standalone script

```bash
node sigaa_browser_sync.js
```

You'll need to set environment variables:
```bash
SIGAA_USERNAME=your_username SIGAA_PASSWORD=your_password node sigaa_browser_sync.js
```

### As a fallback in existing sync

The browser automation is automatically used as a fallback when the regular API finds no files in a course. Just run the normal sigaa_sync.js script:

```bash
node sigaa_sync.js --user-id=20250104501 --username=your_username --password=your_password --url=https://sigaa.ufpb.br --institution=UFPB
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

## Troubleshooting

- Ensure cookies are valid (they expire)
- Check network connectivity for downloads
- Browser runs in headless mode by default
- Debug HTML files are saved for troubleshooting

## Integration

The browser sync is integrated as a fallback in `sigaa_sync.js`. When `course.getFiles()` returns no results, it automatically tries browser automation to find and download files.