import test from 'node:test';
import assert from 'node:assert/strict';
import {extractQuote} from '../src/quote.mjs';
test('invalid quotes never become an archive search',()=>{
 for(const q of ['""','"        "','“123    456”','"........"','"abcdefgh','"abcdefgh" "ijklmnop"','"'+ 'x'.repeat(181)+'"'])assert.equal(extractQuote(q),null);
});
test('normalized boundaries and unquoted lookup',()=>{
 assert.equal(extractQuote('posts yesterday'),undefined);
 assert.equal(extractQuote('said “ ABCD   EFG ”'),'ABCD EFG');
 assert.equal(extractQuote('"'+ 'x'.repeat(180)+'"').length,180);
});
import {warning} from '../src/checks.mjs';
test('reject incomplete or padded archive claims before signing',()=>{
 for (const q of ['""','"        "','“123   456”','"short"','"abcdefgh']) assert.ok(warning('Trump posted '+q+' on 2026-12-11'));
 assert.equal(warning('Trump posted "The Fed Is Killing The Market" on 2026-12-11'),'');
});
