export function validateDocumentPayload(body) {
    const { source_type, content, url } = body || {};

    if (!source_type || !["text", "url"].includes(source_type)) {
        return "source_type must be 'text' or 'url'";
    }

    if (source_type === "text") {
        if (!content || content.length < 5) {
            return "content is required when source_type='text'";
        }
    }

    if (source_type === "url") {
        if (!url || !url.startsWith("http")) {
            return "valid url is required when source_type='url'";
        }
    }

    return null;
}
