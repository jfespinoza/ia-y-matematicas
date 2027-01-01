require("./cech.cjs");
const {chromium} = require("playwright-core");
const assert = require("node:assert/strict");
const {pathToFileURL} = require("node:url");
const path = require("node:path");
(async () => {
  const browser = await chromium.launch({executablePath: process.env.CHROME || "/usr/bin/google-chrome"});
  try {
    const remote = process.argv[2].startsWith("https://");
    const base = remote ? process.argv[2] : pathToFileURL(path.resolve(process.argv[2]) + "/").href;
    const sample = process.argv.includes("--fixture");
    for (const width of [1440, 375]) {
      const page = await browser.newPage({viewport:{width,height:width < 500 ? 812 : 980},offline:!remote});
      const errors = [];
      page.on("pageerror", e => errors.push(e.message));
      page.on("requestfailed", r => errors.push(new URL(r.url()).pathname));
      page.on("response", r => {if (r.status()>=400) errors.push(r.status())});
      page.on("request", r => {if (!r.url().startsWith(base) && !r.url().startsWith("data:")) errors.push("Recurso externo")});
      async function check(name) {
        assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth <= innerWidth),true,name);
        assert.equal(await page.evaluate(()=>document.compatMode),"CSS1Compat");
        if (process.env.CAPTURES) await page.screenshot({path:path.join(process.env.CAPTURES,name+width+".png"),fullPage:true});
      }
      await page.goto(base + (remote ? "" : "index.html"));
      await page.evaluate(()=>document.fonts.ready);
      assert.ok(await page.evaluate(()=>[...document.querySelectorAll("body,h1,h2,nav,p,footer,button,label,select,input")].every(el=>getComputedStyle(el).fontFamily.startsWith("Palatino"))));
      if (await page.locator("#radio").count()) {
        const button=page.locator("#pausa"), slide=page.locator("#radio");
        assert.equal(await button.innerText(),"Pausar");
        await button.click();
        assert.equal(await button.innerText(),"Animar");
        await check("portada");
        await slide.press("Home");
        assert.equal(await page.locator("#b0").innerText(),"42");
        assert.equal(await page.locator("#b1").innerText(),"0");
        assert.equal(await page.locator("#aristas").innerText(),"0");
        await slide.press("End");
        assert.ok(Number(await page.locator("#caras").innerText())>0);
        await page.locator("#discos").uncheck();
        await page.locator("#reiniciar").click();
        assert.equal(await slide.inputValue(),"28");
        assert.equal(await page.locator("#b1").innerText(),"10");
        await page.locator("#nube").scrollIntoViewIfNeeded();
        const before=await page.locator("canvas").evaluate(c=>c.toDataURL());
        await button.click();
        await page.waitForFunction(img=>document.querySelector("canvas").toDataURL()!==img,before,{timeout:5000});
        await button.click();
      }
      if (await page.locator("article").count()) {
        if(sample) assert.equal(await page.locator(".turnos a").count(),2);
        await page.locator("a[href='#analisis']").click();
        if (await page.locator(".formula").count()) {
          await page.waitForSelector(".formula mjx-container svg", {timeout:7000});
          assert.equal(await page.locator("[data-mml-node='merror'],[data-mjx-error],merror").count(),0);
          assert.equal(await page.locator(".formula").count(),await page.locator(".formula mjx-container svg").count());
        }
        await check("edicion");
        await page.locator("sup a").first().click();
        assert.match(page.url(),/#ref-F/);
      }
      await page.getByRole("link",{name:"Archivo",exact:true}).click();
      await check("archivo");
      assert.ok(await page.evaluate(()=>[...document.querySelectorAll("select,input,button")].every(el=>getComputedStyle(el).fontFamily.startsWith("Palatino"))));
      if (sample) {
        await page.fill("#buscar","filtracion");
        assert.equal(await page.locator(".entrada:visible").count(),2);
        await page.selectOption("select:nth-of-type(1) >> nth=0","grafos");
        assert.equal(await page.locator(".entrada:visible").count(),0);
        await page.click("#limpiar");
        await page.locator("select").last().selectOption("AM");
        assert.equal(await page.locator(".entrada:visible").count(),1);
        await page.locator(".entrada:visible a").first().click();
        assert.match(page.url(),/AM.html$/);
      }
      await page.locator("nav a[href='metodo.html']").click();
      await check("metodo");
      await page.locator(".brand").click();
      assert.deepEqual(errors,[]);
      await page.close();
      console.log("Chrome",width,"px OK");
    }
  } finally {await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
