from ingestion.source import list_files

PAGE = """<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">{body}</ListBucketResult>"""
ITEM = "<Contents><Key>dataset/wind/{name}</Key><ETag>&quot;{etag}&quot;</ETag><Size>7</Size></Contents>"


def test_keeps_only_parquet_and_follows_pagination():
    pages = [
        PAGE.format(
            body=ITEM.format(name="a.parquet", etag="1")
            + ITEM.format(name="a.csv", etag="2")
            + "<NextContinuationToken>next+page</NextContinuationToken>"
        ),
        PAGE.format(body=ITEM.format(name="b.parquet", etag="3-4")),
    ]
    urls = []

    def fetch(url):
        urls.append(url)
        return pages[len(urls) - 1].encode()

    files = list_files("wind", fetch)

    assert [(f.name, f.etag, f.size) for f in files] == [("a.parquet", "1", 7), ("b.parquet", "3-4", 7)]
    assert "continuation-token=next%2Bpage" in urls[1]
