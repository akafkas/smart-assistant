from vector_backend.utils.chunk_utils import split_text_to_chunks


def test_chunks_cover_the_text_with_the_requested_overlap():
    words = [f"w{i}" for i in range(500)]
    chunks = split_text_to_chunks(" ".join(words), "doc", "md", window=200, overlap=50)

    assert [c.text.split() for c in chunks] == [
        words[0:200], words[150:350], words[300:500], words[450:500]]
    assert [c.chunk_idx for c in chunks] == [0, 1, 2, 3]
    assert len({c.chunk_id for c in chunks}) == 4
    assert {(c.doc_id, c.source_type, c.embedded) for c in chunks} == {("doc", "md", False)}


def test_empty_text_has_no_chunks():
    assert split_text_to_chunks("  \n ", "doc", "text") == []
