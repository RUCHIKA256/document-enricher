// Max content size: 100KB for text, 2KB for URL
const MAX_CONTENT_SIZE = 100 * 1024; // 100KB
const MAX_URL_LENGTH = 2048; // 2KB

export function validateDocumentPayload(body) {
    const { source_type, content, url } = body || {};

    if (!source_type || !["text", "url"].includes(source_type)) {
        return "source_type must be 'text' or 'url'";
    }

    if (source_type === "text") {
        if (!content || content.length < 5) {
            return "content is required when source_type='text'";
        }
        if (content.length > MAX_CONTENT_SIZE) {
            return `content exceeds maximum size of ${MAX_CONTENT_SIZE} bytes`;
        }
    }

    if (source_type === "url") {
        if (!url || !url.startsWith("http")) {
            return "valid url is required when source_type='url'";
        }
        if (url.length > MAX_URL_LENGTH) {
            return `url exceeds maximum length of ${MAX_URL_LENGTH} characters`;
        }
    }

    return null;
}
