from backend.platform.sync.mls_sync import _stream_rows


class FakeCursor:
    def __init__(self, named, rows=()):
        self.named = named
        self.rows = list(rows)
        self.description = None if named else (("fixture_id",), ("status_short",))
        self.itersize = None
        self.executed = None

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def execute(self, query, params):
        self.executed = (query, params)

    def fetchmany(self, size):
        batch, self.rows = self.rows[:size], self.rows[size:]
        return batch


class FakeConnection:
    def __init__(self, rows):
        self.rows = rows
        self.cursors = []

    def cursor(self, name=None):
        cursor = FakeCursor(name is not None, self.rows if name is not None else ())
        self.cursors.append(cursor)
        return cursor


def test_stream_rows_reads_metadata_separately_from_named_cursor():
    connection = FakeConnection([(253001, "FT"), (253002, "FT")])

    batches = list(_stream_rows(
        connection,
        "SELECT fixture_id, status_short FROM public.fixtures_history WHERE league_id = %s",
        (253,),
        "lambda_history_test",
    ))

    assert batches == [[
        {"fixture_id": 253001, "status_short": "FT"},
        {"fixture_id": 253002, "status_short": "FT"},
    ]]
    metadata_cursor, streaming_cursor = connection.cursors
    assert "LIMIT 0" in metadata_cursor.executed[0]
    assert metadata_cursor.executed[1] == (253,)
    assert streaming_cursor.executed[1] == (253,)
    assert streaming_cursor.itersize == 1000
