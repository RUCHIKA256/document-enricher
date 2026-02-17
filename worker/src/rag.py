from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

def tfidf_search(query_text, documents, k=3):
    if not documents:
        return []

    docs = documents + [query_text]

    vectorizer = TfidfVectorizer(stop_words="english")
    matrix = vectorizer.fit_transform(docs)

    sims = cosine_similarity(matrix[-1], matrix[:-1]).flatten()

    best = sims.argsort()[::-1][:k]
    return [documents[i][:700] for i in best]
