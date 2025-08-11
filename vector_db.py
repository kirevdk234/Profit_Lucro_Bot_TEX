from langchain_community.embeddings import OllamaEmbeddings
from langchain_community.vectorstores import Chroma
from langchain_community.llms import Ollama
from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain.chains.question_answering import load_qa_chain
from langchain.prompts import PromptTemplate

def build_qa_chain_from_text(text: str):
    splitter = RecursiveCharacterTextSplitter(chunk_size=1500, chunk_overlap=200)
    chunks = splitter.split_text(text) if text else [""]

    embeddings = OllamaEmbeddings(model="nomic-embed-text")
    vectordb = Chroma.from_texts(chunks, embedding=embeddings, persist_directory="storage")
    vectordb.persist()

    retriever = vectordb.as_retriever(search_kwargs={"k": 5})
    llm = Ollama(model="llama3")

    prompt = PromptTemplate(
        template=(
            "Ты — ассистент, отвечай кратко и по-русски. Понимаешь русский и узбекский.\n\n"
            "{context}\n\nВопрос: {question}\nОтвет:"
        ),
        input_variables=["context", "question"],
    )
    chain = load_qa_chain(llm=llm, chain_type="stuff", prompt=prompt)

    def ask(question: str):
        docs = retriever.get_relevant_documents(question)
        return chain.run(input_documents=docs, question=question)

    return ask
