import { validateDocumentPayload } from "../src/utils/validator.js";
import assert from "assert";

console.log("Running validation tests...\n");

// Test 1: Valid text document
const test1 = validateDocumentPayload({
    source_type: "text",
    content: "This is a valid document with enough content.",
});
assert.strictEqual(test1, null, "Test 1 failed: Valid text should pass");
console.log("✓ Test 1 passed: Valid text document");

// Test 2: Valid URL document
const test2 = validateDocumentPayload({
    source_type: "url",
    url: "https://example.com/article",
});
assert.strictEqual(test2, null, "Test 2 failed: Valid URL should pass");
console.log("✓ Test 2 passed: Valid URL document");

// Test 3: Missing source_type
const test3 = validateDocumentPayload({});
assert.ok(test3.includes("source_type"), "Test 3 failed");
console.log("✓ Test 3 passed: Missing source_type rejected");

// Test 4: Invalid source_type
const test4 = validateDocumentPayload({ source_type: "invalid" });
assert.ok(test4.includes("source_type"), "Test 4 failed");
console.log("✓ Test 4 passed: Invalid source_type rejected");

// Test 5: Text too short
const test5 = validateDocumentPayload({
    source_type: "text",
    content: "Hi",
});
assert.ok(test5.includes("required"), "Test 5 failed");
console.log("✓ Test 5 passed: Short text rejected");

// Test 6: Text too large
const largeContent = "x".repeat(101 * 1024); // 101KB
const test6 = validateDocumentPayload({
    source_type: "text",
    content: largeContent,
});
assert.ok(test6.includes("exceeds"), "Test 6 failed");
console.log("✓ Test 6 passed: Large text rejected");

// Test 7: URL too long
const longUrl = "https://example.com/" + "x".repeat(3000);
const test7 = validateDocumentPayload({
    source_type: "url",
    url: longUrl,
});
assert.ok(test7.includes("exceeds"), "Test 7 failed");
console.log("✓ Test 7 passed: Long URL rejected");

// Test 8: Invalid URL format
const test8 = validateDocumentPayload({
    source_type: "url",
    url: "not-a-url",
});
assert.ok(test8.includes("valid url"), "Test 8 failed");
console.log("✓ Test 8 passed: Invalid URL format rejected");

console.log("\n✅ All validation tests passed!");
