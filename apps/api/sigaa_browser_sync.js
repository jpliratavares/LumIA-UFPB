const originalCwd = process.cwd();
let puppeteer;
try {
    process.chdir(__dirname);
    puppeteer = require('puppeteer');
} finally {
    process.chdir(originalCwd);
}
const fs = require('fs');
const path = require('path');

function parseArgs() {
  const args = process.argv.slice(2);
  const parsed = {};
  for (const arg of args) {
    const [k, v] = arg.split('=');
    if (k && v !== undefined) parsed[k.replace(/^--/, '')] = v;
  }
  return parsed;
}

class SIGAABrowserSync {
    constructor(jsonOutput = false) {
        this.browser = null;
        this.page = null;
        this.cookiesPath = path.join(__dirname, 'data', '20250104501', 'cookies.json');
        this.jsonOutput = jsonOutput;
        this.processedCourses = 0;
    }

    log(message, data = {}) {
        if (this.jsonOutput) {
            console.log(JSON.stringify({
                type: 'log',
                message: message,
                ...data,
                timestamp: new Date().toISOString()
            }));
        } else {
            console.log(message);
        }
    }

    progress(type, data = {}) {
        if (this.jsonOutput) {
            console.log(JSON.stringify({
                type: type,
                ...data,
                timestamp: new Date().toISOString()
            }));
        }
    }

    async init() {
        const launchOptions = {
            headless: true, // Set to true for production, false for debugging
            args: ['--no-sandbox', '--disable-setuid-sandbox']
        };

        if (process.env.PUPPETEER_EXECUTABLE_PATH) {
            launchOptions.executablePath = process.env.PUPPETEER_EXECUTABLE_PATH;
        }

        this.browser = await puppeteer.launch(launchOptions);
        this.page = await this.browser.newPage();

        // Set user agent to avoid detection
        await this.page.setUserAgent('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36');

        // Load cookies if they exist
        if (fs.existsSync(this.cookiesPath)) {
            const cookies = JSON.parse(fs.readFileSync(this.cookiesPath, 'utf8'));
            console.log(`Loading ${cookies.length} cookies from ${this.cookiesPath}`);
            cookies.forEach(cookie => {
                console.log(`  Cookie: ${cookie.name}=${cookie.value.substring(0, 20)}... domain:${cookie.domain || 'none'} path:${cookie.path || 'none'} secure:${cookie.secure || false} httpOnly:${cookie.httpOnly || false}`);
            });
            
            // Validate cookies before setting - ensure they have required fields
            const validCookies = cookies.filter(cookie => {
                const isValid = cookie.name && cookie.value && cookie.domain && cookie.path;
                if (!isValid) {
                    console.log(`  WARNING: Invalid cookie removed: ${JSON.stringify(cookie)}`);
                }
                return isValid;
            });
            
            // Additional validation - check if JSESSIONID looks valid (not too old)
            const now = Date.now();
            const validTimedCookies = validCookies.filter(cookie => {
                // For JSESSIONID, check if it has an expiration or if it's recent
                if (cookie.name === 'JSESSIONID') {
                    // If no expiration set, assume it's valid for this session
                    // In a real scenario, you might want to check expiration
                    return true;
                }
                return true;
            });
            
            console.log(`Setting ${validTimedCookies.length} valid cookies (filtered from ${cookies.length} loaded)`);
            await this.page.setCookie(...validTimedCookies);
            console.log('Cookies loaded successfully');
        } else {
            console.log('No cookies file found, starting fresh login');
        }
    }

    async login(username, password) {
        try {
            console.log('Navigating to SIGAA...');
            await this.page.goto('https://sigaa.ufpb.br/sigaa/logon/', {
                waitUntil: 'networkidle2'
            });

            // Wait a bit and check the page (reduced from 5s to 2s)
            await new Promise(resolve => setTimeout(resolve, 2000));

            // Check if we're already logged in by looking for student portal elements
            const alreadyLoggedIn = await this.page.$('a[href*="verPortalDiscente"], #menu-acessibilidade, .ufrn-marca');
            if (alreadyLoggedIn) {
                console.log('Already logged in (cookies loaded successfully)');
                // Check current cookies
                const currentCookies = await this.page.cookies();
                console.log(`Current session has ${currentCookies.length} cookies`);
                currentCookies.forEach(cookie => {
                    console.log(`  Session cookie: ${cookie.name}=${cookie.value.substring(0, 20)}...`);
                });
                
                // Navigate to student portal to ensure we're on the right page
                console.log('Navigating to student portal...');
                await this.page.goto('https://sigaa.ufpb.br/sigaa/verPortalDiscente.do', {
                    waitUntil: 'networkidle2'
                });
                await new Promise(resolve => setTimeout(resolve, 2000));

                // Check if navigation succeeded
                const currentUrl = this.page.url();
                console.log(`After portal navigation, URL is: ${currentUrl}`);

                if (currentUrl.includes('verPortalDiscente') || currentUrl.includes('discente') || currentUrl.includes('portal')) {
                    console.log('Successfully on student portal');
                    return true;
                } else {
                    console.log('Failed to reach student portal, cookies may be invalid - forcing re-login');
                    // Force re-login by clearing cookies and starting fresh
                    await this.page.deleteCookie(...(await this.page.cookies()));
                    console.log('Cookies cleared, proceeding with fresh login');
                }
            }

            // Save page content for debugging
            const pageContent = await this.page.content();
            fs.writeFileSync('debug_login_page.html', pageContent);

            // Try different selectors for the login form
            const loginSelectors = [
                'input[name="user.login"]',
                'input[id="user.login"]',
                'input[placeholder*="usuário" i]',
                'input[placeholder*="user" i]',
                'input[type="text"]',
                '#username',
                '#user'
            ];

            let loginInput = null;
            for (const selector of loginSelectors) {
                try {
                    await this.page.waitForSelector(selector, { timeout: 5000 });
                    loginInput = await this.page.$(selector);
                    if (loginInput) {
                        console.log(`Found login input with selector: ${selector}`);
                        break;
                    }
                } catch (e) {
                    continue;
                }
            }

            if (!loginInput) {
                console.error('Could not find login input field');
                // Log page content for debugging
                const content = await this.page.content();
                console.log('Page content (first 1000 chars):', content.substring(0, 1000));
                return false;
            }

            // Find password input
            const passwordSelectors = [
                'input[name="user.password"]',
                'input[id="user.password"]',
                'input[type="password"]',
                '#password',
                '#pass'
            ];

            let passwordInput = null;
            for (const selector of passwordSelectors) {
                try {
                    passwordInput = await this.page.$(selector);
                    if (passwordInput) {
                        console.log(`Found password input with selector: ${selector}`);
                        break;
                    }
                } catch (e) {
                    continue;
                }
            }

            if (!passwordInput) {
                console.error('Could not find password input field');
                return false;
            }

            // Fill login form
            await loginInput.type(username);
            await passwordInput.type(password);

            // Find and click submit button
            const submitSelectors = [
                'input[type="submit"][value*="Entrar" i]',
                'input[type="submit"]',
                'button[type="submit"]',
                'input[value*="Login" i]',
                'button',
                '#login-button',
                '.login-button'
            ];

            let submitButton = null;
            for (const selector of submitSelectors) {
                try {
                    submitButton = await this.page.$(selector);
                    if (submitButton) {
                        console.log(`Found submit button with selector: ${selector}`);
                        break;
                    }
                } catch (e) {
                    continue;
                }
            }

            if (!submitButton) {
                console.error('Could not find submit button');
                return false;
            }

            // Click login button
            await submitButton.click();

            // Wait for navigation
            await this.page.waitForNavigation({ waitUntil: 'networkidle2' });

            // Save page content after login attempt
            const afterLoginContent = await this.page.content();
            fs.writeFileSync('debug_after_login.html', afterLoginContent);

            // Save cookies - filter and keep only essential ones
            const allCookies = await this.page.cookies();
            const essentialCookies = allCookies.filter(cookie => 
                cookie.name === 'JSESSIONID' || 
                cookie.name === '_75851' ||
                cookie.name.startsWith('_')
            );
            
            // Keep only the most recent JSESSIONID (last one in the array)
            const jsessionCookies = essentialCookies.filter(c => c.name === 'JSESSIONID');
            const otherCookies = essentialCookies.filter(c => c.name !== 'JSESSIONID');
            
            let finalCookies = otherCookies;
            if (jsessionCookies.length > 0) {
                // Keep only the last JSESSIONID (most recent)
                finalCookies.push(jsessionCookies[jsessionCookies.length - 1]);
            }
            
            console.log(`Saving ${finalCookies.length} essential cookies (filtered from ${allCookies.length} total)`);
            finalCookies.forEach(cookie => {
                console.log(`  Saving: ${cookie.name}=${cookie.value.substring(0, 20)}...`);
            });
            
            fs.writeFileSync(this.cookiesPath, JSON.stringify(finalCookies, null, 2));

            console.log('Login successful');
            return true;
        } catch (error) {
            console.error('Login failed:', error);
            // Save error page content
            try {
                const errorContent = await this.page.content();
                fs.writeFileSync('debug_login_error.html', errorContent);
            } catch (e) {
                console.error('Could not save error page content:', e);
            }
            return false;
        }
    }

    async navigateToCourses() {
        try {
            console.log('Navigating to courses...');

            // Look for course links - SIGAA beta uses different selectors
            const courseLinks = await this.page.$$('a[href*="verPortalDiscente"], a[href*="jsfcljs"]');

            if (courseLinks.length === 0) {
                // Try to find the student portal link
                const portalLink = await this.page.$('a[href*="portalDiscente"]');
                if (portalLink) {
                    await portalLink.click();
                    await this.page.waitForNavigation({ waitUntil: 'networkidle2' });
                }
            }

            // Wait a bit for dynamic content
            await new Promise(resolve => setTimeout(resolve, 2000));

            return true;
        } catch (error) {
            console.error('Navigation to courses failed:', error);
            return false;
        }
    }

    async getCourses() {
        try {
            // Ensure we're on the student portal first
            console.log('Ensuring we are on student portal...');
            const currentUrl = this.page.url();
            if (!currentUrl.includes('verPortalDiscente')) {
                await this.page.goto('https://sigaa.ufpb.br/sigaa/verPortalDiscente.do', {
                    waitUntil: 'networkidle2'
                });
                await new Promise(resolve => setTimeout(resolve, 2000));
            }
            
            // First, navigate to the courses page
            console.log('Navigating to courses page...');
            const response = await this.page.goto('https://sigaa.ufpb.br/sigaa/portais/discente/turmas.jsf', {
                waitUntil: 'networkidle2'
            });
            console.log('Navigation response status:', response.status());
            console.log('Navigation response URL:', response.url());
            
            // Check cookies being sent
            const requestCookies = await this.page.cookies();
            console.log(`Sending ${requestCookies.length} cookies in request`);
            
            // Wait a bit for the page to load
            await new Promise(resolve => setTimeout(resolve, 3000));
            
            // Check if we're on the right page
            const finalUrl = this.page.url();
            console.log('Current URL after navigation:', finalUrl);
            
            // Save current page content for debugging
            const pageContent = await this.page.content();
            fs.writeFileSync('debug_course_page.html', pageContent);

            // Extract course links from the landing page
            const courseLinks = await this.page.$$eval('a[onclick*="jsfcljs"]', links =>
                links
                    .filter(link => link.onclick && link.onclick.toString().includes('idTurma'))
                    .map(link => {
                        const onclickText = link.onclick.toString();
                        const match = onclickText.match(/jsfcljs\(document\.getElementById\('([^']+)'\),\s*(\{[^}]+\})/);
                        if (match) {
                            const [, formId, paramsStr] = match;
                            try {
                                // Extract parameters from the onclick
                                const params = {};
                                const paramMatches = paramsStr.match(/'([^']+)':'([^']+)'/g);
                                if (paramMatches) {
                                    paramMatches.forEach(param => {
                                        const [, key, value] = param.match(/'([^']+)':'([^']+)'/);
                                        params[key] = value;
                                    });
                                }
                                return {
                                    title: link.textContent.trim(),
                                    formId,
                                    params
                                };
                            } catch (e) {
                                console.error('Error parsing onclick:', onclickText);
                            }
                        }
                        return null;
                    })
                    .filter(course => course !== null)
            );

            console.log(`Found ${courseLinks.length} courses via browser`);
            courseLinks.forEach(course => {
                console.log(`- ${course.title} (idTurma: ${course.params.idTurma})`);
            });

            // If no courses found, try alternative selectors
            if (courseLinks.length === 0) {
                console.log('No courses found with jsfcljs selector, trying alternatives...');

                // Try to find courses in table structure (similar to API)
                const tableCourses = await this.page.$$eval('.listagem tbody tr', rows =>
                    rows.map(row => {
                        const cells = row.querySelectorAll('td');
                        if (cells.length >= 4) {
                            const titleCell = cells[0];
                            const buttonCell = cells[cells.length - 1];
                            
                            const title = titleCell.textContent.trim();
                            const button = buttonCell.querySelector('a[onclick], input[type="submit"], button');
                            
                            if (title && button) {
                                const onclick = button.onclick ? button.onclick.toString() : 
                                               button.getAttribute('onclick');
                                
                                if (onclick && onclick.includes('jsfcljs')) {
                                    const match = onclick.match(/jsfcljs\(document\.getElementById\('([^']+)'\),\s*(\{[^}]+\})/);
                                    if (match) {
                                        const [, formId, paramsStr] = match;
                                        try {
                                            const params = {};
                                            const paramMatches = paramsStr.match(/'([^']+)':'([^']+)'/g);
                                            if (paramMatches) {
                                                paramMatches.forEach(param => {
                                                    const [, key, value] = param.match(/'([^']+)':'([^']+)'/);
                                                    params[key] = value;
                                                });
                                            }
                                            return {
                                                title,
                                                formId,
                                                params
                                            };
                                        } catch (e) {
                                            console.error('Error parsing table onclick:', onclick);
                                        }
                                    }
                                }
                            }
                        }
                        return null;
                    }).filter(course => course !== null)
                );

                if (tableCourses.length > 0) {
                    console.log(`Found ${tableCourses.length} courses via table parsing`);
                    tableCourses.forEach(course => console.log(`  Table course: ${course.title} (idTurma: ${course.params.idTurma})`));
                    courseLinks = tableCourses;
                } else {
                    console.log('No courses found via table parsing either');
                    // Try to find any links that might be courses
                    const allLinks = await this.page.$$eval('a', links =>
                        links.map(link => ({
                            text: link.textContent.trim(),
                            href: link.href,
                            onclick: link.onclick ? link.onclick.toString() : null
                        })).filter(link =>
                            link.text && link.text.length > 0 &&
                            !link.text.toLowerCase().includes('voltar') &&
                            !link.text.toLowerCase().includes('sair') &&
                            !link.text.toLowerCase().includes('ajuda') &&
                            !link.text.toLowerCase().includes('menu')
                        )
                    );

                    console.log(`Found ${allLinks.length} total links on page`);
                    allLinks.slice(0, 10).forEach(link => {
                        console.log(`  Link: "${link.text}" -> ${link.href}`);
                    });
                }
            }

            return courseLinks;
        } catch (error) {
            console.error('Failed to get courses via browser:', error);
            return [];
        }
    }

    async accessCourse(course) {
        try {
            console.log(`Accessing course: ${course.title} (idTurma: ${course.params.idTurma})`);

            // Try to find and click the course link directly
            const courseLink = await this.page.$(`a[onclick*="${course.params.idTurma}"]`);
            if (courseLink) {
                console.log('Found course link, clicking...');
                await courseLink.click();
                await this.page.waitForNavigation({ waitUntil: 'networkidle2', timeout: 30000 });
                console.log(`Successfully navigated to course: ${course.title}`);
                return true;
            }

            // Fallback: try to execute the jsfcljs function directly
            console.log('Course link not found, trying jsfcljs execution...');
            await this.page.evaluate((courseData) => {
                // Try to find the form dynamically
                const forms = document.querySelectorAll('form');
                let targetForm = null;

                for (const form of forms) {
                    if (form.id && (form.id.includes('form') || form.id.includes('j_id'))) {
                        targetForm = form;
                        break;
                    }
                }

                if (!targetForm) {
                    // Use the first form as fallback
                    targetForm = forms[0];
                }

                if (!targetForm) {
                    throw new Error('No form found on page');
                }

                // Add hidden inputs for the parameters
                for (const [key, value] of Object.entries(courseData.params)) {
                    const input = document.createElement('input');
                    input.type = 'hidden';
                    input.name = key;
                    input.value = value;
                    targetForm.appendChild(input);
                }

                // Submit the form
                targetForm.submit();
            }, course);

            // Wait for navigation
            await this.page.waitForNavigation({ waitUntil: 'networkidle2', timeout: 30000 });

            console.log(`Successfully navigated to course: ${course.title}`);
            return true;
        } catch (error) {
            console.error(`Failed to access course ${course.title}:`, error);
            return false;
        }
    }

    async getFilesFromCourse() {
        try {
            const files = [];

            // First, try to click on the "Arquivos" tab to show file links
            console.log('Looking for "Arquivos" tab to activate file section...');
            try {
                // Use page.evaluate to find and click the Arquivos link
                const clickedArquivos = await this.page.evaluate(() => {
                    const links = Array.from(document.querySelectorAll('a'));
                    const arquivosLink = links.find(link => 
                        link.textContent.trim().toLowerCase().includes('arquivos') ||
                        link.textContent.trim().toLowerCase().includes('materiais') ||
                        link.textContent.trim().toLowerCase().includes('anexos')
                    );
                    
                    if (arquivosLink) {
                        arquivosLink.click();
                        return true;
                    }
                    return false;
                });
                
                if (clickedArquivos) {
                    console.log('Successfully clicked "Arquivos" tab');
                    await new Promise(resolve => setTimeout(resolve, 2000)); // Wait for dynamic content (reduced from 3s)
                    
                    // Check if dynamic content loaded by looking for file-related elements
                    const fileElements = await this.page.$$('.file-item, .arquivo-item, .material-item, a[href*=".pdf"], a[href*="sig-arq"]');
                    console.log(`Found ${fileElements.length} potential file elements after clicking tab`);
                    
                    if (fileElements.length > 0) {
                        console.log('Dynamic content loaded, file elements found');
                    } else {
                        console.log('No dynamic file elements found, content may still be loading...');
                        await new Promise(resolve => setTimeout(resolve, 2000)); // Wait a bit more
                        
                        // Save page content after clicking Arquivos tab for debugging
                        const pageContent = await this.page.content();
                        fs.writeFileSync(`debug_arquivos_tab_${Date.now()}.html`, pageContent);
                        console.log('Page content saved for debugging after clicking Arquivos tab');
                        
                        // Check for iframes that might contain the file content
                        const iframes = await this.page.$$('iframe');
                        console.log(`Found ${iframes.length} iframes on page`);
                        
                        if (iframes.length > 0) {
                            console.log('Checking iframe content...');
                            for (let i = 0; i < Math.min(iframes.length, 3); i++) {
                                try {
                                    const frame = await iframes[i].contentFrame();
                                    if (frame) {
                                        const iframeLinks = await frame.$$eval('a', links => 
                                            links.map(link => ({
                                                text: link.textContent.trim(),
                                                href: link.href
                                            })).filter(link => 
                                                link.href && 
                                                (link.href.includes('.pdf') || link.href.includes('sig-arq'))
                                            )
                                        );
                                        console.log(`Iframe ${i} has ${iframeLinks.length} file links`);
                                        if (iframeLinks.length > 0) {
                                            console.log('Found files in iframe:', iframeLinks);
                                        }
                                    }
                                } catch (e) {
                                    console.log(`Could not check iframe ${i}:`, e.message);
                                }
                            }
                        }
                    }
                } else {
                    console.log('No "Arquivos" tab found via text search');
                }
            } catch (error) {
                console.log('Could not activate files tab:', error.message);
            }

            // Look for file download links - various patterns for SIGAA
            const fileSelectors = [
                'a[href*="arquivo"]',
                'a[href*="download"]',
                'a[href*="file"]',
                'a[href*="anexo"]',
                'a[href*="material"]',
                'a[href*=".pdf"]',
                'a[href*=".doc"]',
                'a[href*=".docx"]',
                'a[href*=".xls"]',
                'a[href*=".xlsx"]',
                'a[href*=".ppt"]',
                'a[href*=".pptx"]',
                'a[href*="sig-arq.ufpb.br"]',  // Direct match for sig-arq domain
                'a[href*="arquivos/"]',         // Direct match for arquivos path
                'a[onclick*="jsfcljs"]',         // JSF download links
                'img[title*="Baixar Arquivo"]',  // File download icons
                'a img[src*="page_white_put.png"]' // Specific file download icon
            ];

            for (const selector of fileSelectors) {
                const elements = await this.page.$$(selector);
                for (const element of elements) {
                    // Check if this is an image element
                    const tagName = await element.evaluate(el => el.tagName.toLowerCase());
                    const isImage = tagName === 'img';
                    
                    let href, text, onclick;
                    
                    if (isImage) {
                        // For images, we need to find the parent link or get the onclick from the image
                        const parentLink = await element.evaluate(el => {
                            let parent = el.parentElement;
                            while (parent && parent.tagName.toLowerCase() !== 'a') {
                                parent = parent.parentElement;
                            }
                            return parent ? {
                                href: parent.href,
                                text: parent.textContent.trim(),
                                onclick: parent.getAttribute('onclick')
                            } : null;
                        });
                        
                        if (parentLink) {
                            href = parentLink.href;
                            text = parentLink.text;
                            onclick = parentLink.onclick;
                        } else {
                            // Image doesn't have a parent link, check if image itself has onclick
                            onclick = await element.evaluate(el => el.getAttribute('onclick'));
                            href = '#'; // Default for images without parent links
                            text = await element.evaluate(el => el.getAttribute('title') || el.getAttribute('alt') || 'arquivo_imagem');
                        }
                        
                        console.log(`Found download icon image: "${text}" ${parentLink ? '(with parent link)' : '(direct onclick)'}`);
                    } else {
                        // Regular link processing
                        href = await element.evaluate(el => el.href);
                        text = await element.evaluate(el => el.textContent.trim());
                        onclick = await element.evaluate(el => el.getAttribute('onclick'));
                    }

                    // Special handling for JSF links (both regular links and image parent links)
                    if ((selector === 'a[onclick*="jsfcljs"]' || isImage) && onclick && onclick.includes('jsfcljs')) {
                        // This is a JSF download link, extract file info
                        console.log(`Found JSF download link: "${text}" with onclick: ${onclick.substring(0, 100)}...`);
                        
                        // Only process links that look like actual file downloads
                        // Skip navigation links and only keep file download links
                        const isFileDownload = 
                            text.toLowerCase().includes('baixar') || 
                            text.toLowerCase().includes('download') ||
                            onclick.includes('id\':\'') || // Has an id parameter
                            onclick.includes('formAva:j_id_jsp') || // Specific file download pattern
                            selector.includes('page_white_put.png') || // Download icon
                            selector.includes('Baixar Arquivo'); // Download title
                        
                        if (!isFileDownload) {
                            console.log(`Skipping JSF navigation link: "${text}"`);
                            continue;
                        }
                        
                        // For JSF links, we can try to construct a download URL or simulate the click
                        // For now, we'll mark it as a potential file and handle download differently
                        files.push({ 
                            name: text || 'arquivo_jsf_sem_nome', 
                            url: 'jsf:' + onclick, // Special marker for JSF links
                            onclick: onclick 
                        });
                        continue; // Skip normal processing for JSF links
                    }

                    // Skip if href is empty or just "#" (but not for JSF links we already handled)
                    if (!href || href === '#' || href.includes('javascript:')) continue;

                    // Skip navigation links
                    if (text.toLowerCase().includes('voltar') ||
                        text.toLowerCase().includes('menu') ||
                        text.toLowerCase().includes('início')) continue;

                    // Check if it's actually a SIGAA file link (not external links)
                    if ((href.includes('/sigaa/') || href.includes('sigaa.ufpb.br') || href.includes('sig-arq.ufpb.br')) &&
                        (href.includes('id=') || href.includes('file') || href.includes('download') ||
                         href.match(/\.(pdf|doc|docx|xls|xlsx|ppt|pptx|zip|rar|txt)$/i))) {
                        files.push({ name: text || 'arquivo_sem_nome', url: href });
                    }

                    // Special handling for malformed Google Drive links
                    if (href.includes('drive.google.com') && href.includes('%20https:/drive.google.com')) {
                        // Extract the actual Google Drive URL from malformed SIGAA link
                        const driveMatch = href.match(/%20(https?:\/drive\.google\.com[^\s"]*)/);
                        if (driveMatch) {
                            const cleanDriveUrl = driveMatch[1].replace(/^\/+/, 'https://');
                            files.push({ name: text || 'arquivo_google_drive', url: cleanDriveUrl });
                        }
                    }
                }
            }

            // Also look for links in tables or lists that might contain files
            const tableLinks = await this.page.$$('table a, .file-list a, .material a');
            for (const link of tableLinks) {
                const href = await link.evaluate(el => el.href);
                const text = await link.evaluate(el => el.textContent.trim());

                if (href && href !== '#' && !href.includes('javascript:') &&
                    (href.includes('/sigaa/') || href.includes('sigaa.ufpb.br') || href.includes('sig-arq.ufpb.br')) &&
                    (href.includes('id=') || href.match(/\.(pdf|doc|docx|xls|xlsx|ppt|pptx|zip|rar|txt)$/i))) {
                    files.push({ name: text || 'arquivo_sem_nome', url: href });
                }

                // Special handling for malformed Google Drive links in table links
                if (href && href.includes('drive.google.com') && href.includes('%20https:/drive.google.com')) {
                    // Extract the actual Google Drive URL from malformed SIGAA link
                    const driveMatch = href.match(/%20(https?:\/drive\.google\.com[^\s"]*)/);
                    if (driveMatch) {
                        const cleanDriveUrl = driveMatch[1].replace(/^\/+/, 'https://');
                        files.push({ name: text || 'arquivo_google_drive', url: cleanDriveUrl });
                    }
                }
            }

            // BROAD SEARCH: Look for ANY link with file extensions
            console.log('Performing broad search for file links...');
            const allLinks = await this.page.$$eval('a', links =>
                links.map(link => ({
                    text: link.textContent.trim(),
                    href: link.href,
                    title: link.title || ''
                }))
            );

            console.log(`Found ${allLinks.length} total links on page:`);
            if (allLinks.length === 0) {
                console.log('WARNING: No links found on page! Page might not be loaded correctly.');
                // Save page content for debugging
                const pageContent = await this.page.content();
                fs.writeFileSync('debug_no_links.html', pageContent);
                console.log('Page content saved to debug_no_links.html for analysis');
            } else {
                allLinks.slice(0, 20).forEach((link, index) => {
                    console.log(`  ${index + 1}. "${link.text}" -> ${link.href}`);
                });
            }

            // Now filter for actual file links
            const fileLinks = allLinks.filter(link =>
                link.href &&
                link.href !== '#' &&
                !link.href.includes('javascript:') &&
                !link.href.includes('drive.google.com') && // Skip Google Drive for now
                (link.href.match(/\.(pdf|doc|docx|xls|xlsx|ppt|pptx|zip|rar|txt)$/i) ||
                 link.href.includes('sig-arq.ufpb.br') ||
                 link.href.includes('/arquivos/'))
            );

            console.log(`Found ${fileLinks.length} potential file links in broad search:`);
            fileLinks.forEach((link, index) => {
                console.log(`  ${index + 1}. "${link.text}" -> ${link.href}`);
                if (link.href.includes('sig-arq.ufpb.br') ||
                    link.href.match(/\.(pdf|doc|docx|xls|xlsx|ppt|pptx|zip|rar|txt)$/i)) {
                    files.push({ name: link.text || 'arquivo_sem_nome', url: link.href });
                }
            });

            // Remove duplicates
            const uniqueFiles = files.filter((file, index, self) =>
                index === self.findIndex(f => f.url === file.url)
            );

            console.log(`Found ${uniqueFiles.length} files in course`);
            uniqueFiles.forEach(file => console.log(`  - ${file.name}: ${file.url}`));

            return uniqueFiles;
        } catch (error) {
            console.error('Failed to get files:', error);
            return [];
        }
    }

    async downloadFile(fileUrl, fileName, downloadDir) {
        try {
            console.log(`Attempting to download: ${fileName} from ${fileUrl}`);
            
            // Special handling for JSF links
            if (fileUrl.startsWith('jsf:')) {
                console.log(`Found JSF link: ${fileUrl}`);
                
                // For JSF links, we need to simulate clicking the link in the browser
                // The onclick attribute contains the jsfcljs function call
                const onclickCode = fileUrl.substring(4); // Remove 'jsf:' prefix
                
                console.log(`Executing JSF onclick: ${onclickCode.substring(0, 100)}...`);
                
                // Execute the onclick code in the browser context
                // This should trigger the file download
                await this.page.evaluate((code) => {
                    // Create a temporary function to execute the onclick code
                    const tempFunc = new Function(code);
                    tempFunc();
                }, onclickCode);
                
                // Wait a bit for the download to start (reduced from 3s)
                await new Promise(resolve => setTimeout(resolve, 2000));
                
                console.log(`JSF download initiated for: ${fileName}`);
                // Note: Actual file download handling would require monitoring browser downloads
                // For now, we'll just mark it as attempted
                return true;
            }
            
            // Special handling for Google Drive links
            if (fileUrl.includes('drive.google.com')) {
                console.log(`Found Google Drive link: ${fileUrl}`);
                console.log(`Note: Google Drive files require manual download`);
                
                // Create a text file with the link for reference
                const linkFilePath = path.join(downloadDir, `${fileName}_link.txt`);
                const linkContent = `Google Drive Link: ${fileUrl}\n\nThis file is hosted on Google Drive and requires manual download.\nPlease visit the link above to download the file.`;
                
                fs.writeFileSync(linkFilePath, linkContent, 'utf8');
                console.log(`Created link reference file: ${linkFilePath}`);
                return true;
            }
            
            // Get cookies from the browser session
            const cookies = await this.page.cookies();
            const cookieString = cookies.map(c => `${c.name}=${c.value}`).join('; ');
            
            // Use fetch or axios to download with cookies
            const https = require('https');
            const url = require('url');
            
            return new Promise((resolve, reject) => {
                const parsedUrl = url.parse(fileUrl);
                const options = {
                    hostname: parsedUrl.hostname,
                    path: parsedUrl.path,
                    headers: {
                        'Cookie': cookieString,
                        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
                    }
                };
                
                const req = https.get(options, (res) => {
                    if (res.statusCode === 200) {
                        const filePath = path.join(downloadDir, fileName);
                        const fileStream = fs.createWriteStream(filePath);
                        
                        res.pipe(fileStream);
                        
                        fileStream.on('finish', () => {
                            fileStream.close();
                            console.log(`Successfully downloaded: ${fileName}`);
                            resolve(true);
                        });
                        
                        fileStream.on('error', (err) => {
                            console.error(`Error writing file ${fileName}:`, err);
                            fs.unlink(filePath, () => {}); // Delete partial file
                            reject(err);
                        });
                    } else {
                        console.error(`Failed to download ${fileName}: HTTP ${res.statusCode}`);
                        resolve(false);
                    }
                });
                
                req.on('error', (err) => {
                    console.error(`Error downloading ${fileName}:`, err);
                    reject(err);
                });
                
                req.setTimeout(30000, () => {
                    req.destroy();
                    console.error(`Timeout downloading ${fileName}`);
                    resolve(false);
                });
            });
        } catch (error) {
            console.error(`Error downloading ${fileName}:`, error);
            return false;
        }
    }

    async close() {
        if (this.browser) {
            await this.browser.close();
            this.browser = null;
            this.page = null;
        }
    }

    async syncAllCourses(username, password) {
        try {
            this.log('Iniciando sincronização SIGAA...');
            await this.init();

            if (!(await this.login(username, password))) {
                throw new Error('Login failed');
            }

            this.progress('login_success');

            const courses = await this.getCourses();
            this.progress('courses_found', { count: courses.length });

            for (const course of courses) {
                this.processedCourses++;
                this.progress('course_processing', {
                    course_name: course.title,
                    course_id: course.id,
                    processed: this.processedCourses,
                    total: courses.length
                });

                // Ensure we're back on the courses page before accessing each course
                this.log('Ensuring we are on courses page...');
                const currentUrl = this.page.url();
                if (!currentUrl.includes('turmas.jsf')) {
                    await this.page.goto('https://sigaa.ufpb.br/sigaa/portais/discente/turmas.jsf', {
                        waitUntil: 'networkidle2'
                    });
                    await new Promise(resolve => setTimeout(resolve, 2000));
                }

                if (await this.accessCourse(course)) {
                    const files = await this.getFilesFromCourse();

                    this.progress('files_found', {
                        course_id: course.id,
                        course_name: course.title,
                        files: files.map(f => ({ name: f.name, url: f.url }))
                    });

                    // Create course directory
                    const courseDir = path.join(__dirname, 'data', '20250104501', course.title.replace(/[^a-zA-Z0-9]/g, '_'));
                    if (!fs.existsSync(courseDir)) {
                        fs.mkdirSync(courseDir, { recursive: true });
                    }

                    // Download files
                    for (const file of files) {
                        await this.downloadFile(file.url, file.name, courseDir);
                    }
                }

                // Go back to the main courses page for the next course
                this.log('Returning to courses page for next course...');
                await this.page.goto('https://sigaa.ufpb.br/sigaa/portais/discente/turmas.jsf', {
                    waitUntil: 'networkidle2'
                });
                await new Promise(resolve => setTimeout(resolve, 1000));
            }

            console.log('Sync completed successfully');
        } catch (error) {
            console.error('Sync failed:', error);
        } finally {
            if (this.browser) {
                await this.browser.close();
            }
        }
    }
}

// Usage example
if (require.main === module) {
    const args = parseArgs();
    const jsonOutput = args['json-output'] === 'true' || args['json-output'] === true;
    const sync = new SIGAABrowserSync(jsonOutput);

    const username = args.username || process.env.SIGAA_USERNAME;
    const password = args.password || process.env.SIGAA_PASSWORD;

    if (!username || !password) {
        console.error('SIGAA credentials are required. Set SIGAA_USERNAME and SIGAA_PASSWORD before running this script.');
        process.exit(1);
    }

    sync.syncAllCourses(username, password);
}

module.exports = SIGAABrowserSync;
