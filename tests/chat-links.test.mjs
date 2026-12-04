import test from "node:test";
import assert from "node:assert/strict";
import {normalizeChatLinks,safeHref} from "../frontend/src/chat-links.ts";
test("HTML anchor becomes safe Markdown, with entities and no executable markup",()=>{
  assert.equal(normalizeChatLinks('<a href="https://example.com/?a=1&amp;b=2" onclick="alert(1)">A &amp; B</a>'),'[A & B](<https://example.com/?a=1&b=2>)');
  assert.equal(normalizeChatLinks('<a href="javascript:alert(1)">Bad</a>'),'Bad');
  assert.equal(normalizeChatLinks('<a href="https://example.com"><b>Safe</b></a>'),'[Safe](<https://example.com/>)');
  for(const url of ["javascript:alert(1)","data:text/html,test","https://u:p@example.com","/relative","https://example.com/a b"])assert.equal(safeHref(url),null);
});
test("existing URLs, Markdown and code remain unchanged",()=>{
  for(const content of ["https://example.com","[Label](https://example.com)", "\x60<a href='https://example.com'>code</a>\x60", "\x60\x60\x60html\n<a href='https://example.com'>code</a>\n\x60\x60\x60"])assert.equal(normalizeChatLinks(content),content);
});
