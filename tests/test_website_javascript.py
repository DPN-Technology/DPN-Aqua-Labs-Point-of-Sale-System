import shutil
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")


@unittest.skipUnless(NODE, "Node.js is required for the website JavaScript regression")
class WebsiteJavaScriptTests(unittest.TestCase):
    def test_checkout_retains_key_until_confirmed(self):
        script = r"""
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const crypto = require('node:crypto').webcrypto;

function storage() {
    const values = new Map();
    return {
        getItem: key => values.has(key) ? values.get(key) : null,
        setItem: (key, value) => values.set(key, String(value)),
        removeItem: key => values.delete(key),
    };
}
const localStorage = storage(), sessionStorage = storage();
localStorage.setItem('dpnAquaCart', JSON.stringify([{product_id:1,name:'Test',price:10,quantity:1,stock:5}]));
const button = {disabled:false}, error = {textContent:''}, items = {innerHTML:''}, total = {textContent:''};
let submit;
const form = {
    addEventListener: (type, handler) => {if(type === 'submit') submit = handler;},
    querySelector: () => button,
};
const document = {
    getElementById: id => ({checkoutItems:items,checkoutTotal:total,checkoutForm:form,checkoutError:error}[id] || null),
    querySelectorAll: () => [],
    addEventListener: () => {},
    documentElement: {dataset:{}},
};
class FormData {
    entries() {return Object.entries({name:'Test Guest',email:'guest@example.invalid',fulfillment:'STORE_PICKUP',notes:''})[Symbol.iterator]();}
}
const requests = [], location = {href:''};
let failRequest;
const sandbox = {document,localStorage,sessionStorage,crypto,FormData,location,
    setInterval:() => 0,setTimeout:() => 0,
    fetch:(url,options) => {requests.push(options);return new Promise((resolve,reject) => {failRequest=reject;});}};
vm.runInNewContext(fs.readFileSync(process.argv[1],'utf8'), sandbox);

(async () => {
    const event = {preventDefault(){}};
    const first = submit(event), duplicate = submit(event);
    assert.equal(requests.length,1);
    assert.equal(button.disabled,true);
    const key = requests[0].headers['Idempotency-Key'];
    assert.ok(key);
    failRequest(new Error('network failure'));
    await Promise.all([first,duplicate]);
    assert.match(error.textContent,/status is unknown/i);
    assert.equal(sessionStorage.getItem('dpnWebsiteOrderKey'),key);
    assert.equal(button.disabled,false);

    sandbox.fetch = async (url,options) => {requests.push(options);return {ok:false,status:429,json:async()=>({detail:'Too many requests'})};};
    await submit(event);
    assert.equal(requests[1].headers['Idempotency-Key'],key);
    assert.equal(sessionStorage.getItem('dpnWebsiteOrderKey'),key);

    sandbox.fetch = async () => ({ok:false,status:409,json:async()=>({detail:'Idempotency key was already used for a different order'})});
    await submit(event);
    assert.match(error.textContent,/previous order may already have been placed/i);
    assert.equal(sessionStorage.getItem('dpnWebsiteOrderKey'),key);

    sandbox.fetch = async () => ({ok:true,status:200,json:async()=>({redirect:'/order/TEST'})});
    await submit(event);
    assert.equal(sessionStorage.getItem('dpnWebsiteOrderKey'),null);
    assert.deepEqual(JSON.parse(localStorage.getItem('dpnAquaCart')),[]);
    assert.equal(location.href,'/order/TEST');
})().catch(error => {console.error(error);process.exitCode=1;});
"""
        assert NODE is not None
        result = subprocess.run(
            [NODE, "-e", script, str(ROOT / "website" / "static" / "site.js")],
            cwd=ROOT, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()