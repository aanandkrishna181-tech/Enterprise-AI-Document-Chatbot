
from app.services.retrieval import retrieve_relevant_chunks

question = "What is CI/CD pipeline?"

results = retrieve_relevant_chunks(question, top_k=3)

print("\nQuestion:", question)
print("\nRelevant document content:\n")

if not results:
    print("No relevant documents found.")

for index, result in enumerate(results, start=1):

    chunk = result["chunk"]

    print(f"\nSOURCE {index}")
    print("-" * 50)

    print("Document:", chunk.get("original_filename", "Unknown document"))
    print("Page:", chunk.get("page") or "Not available")
    print("Document ID:", chunk.get("document_id", "Unknown"))
    print("Chunk Index:", chunk.get("chunk_index", "Unknown"))
    print("Similarity Score:", round(result["score"], 4))

    print("\nContent:")
    print(chunk.get("text", ""))

    print("-" * 50)
