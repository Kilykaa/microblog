from flask import current_app


def add_to_index(index, model):
    if current_app.elasticsearch is None:
        return

    payload = {}

    for field in model.__searchable__:
        payload[field] = getattr(model, field)

    current_app.elasticsearch.index(
        index=index,
        id=model.id,
        document=payload
    )


def remove_from_index(index, model):
    current_app.elasticsearch.options(
        ignore_status=404
    ).delete(
        index=index,
        id=model.id
    )

    current_app.elasticsearch.delete(
        index=index,
        id=model.id,
        ignore_status=404
    )


def query_index(index, query, page, per_page):
    if current_app.elasticsearch is None:
        return [], 0

    search = current_app.elasticsearch.search(
        index=index,
        query={
            'multi_match': {
                'query': query,
                'fields': ['*']
            }
        },
        from_=(page - 1) * per_page,
        size=per_page,
        track_total_hits=True
    )

    ids = [
        int(hit['_id'])
        for hit in search['hits']['hits']
    ]

    return ids, search['hits']['total']['value']