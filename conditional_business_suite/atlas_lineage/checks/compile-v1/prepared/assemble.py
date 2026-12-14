"""Output map/set normalization only; no graph traversal, database or oracle."""


def assemble(root_guid, headers, relations):
    triples = {(r['fromEntityId'], r['toEntityId'], r['relationshipId']) for r in relations}
    referenced = {guid for a, b, _ in triples for guid in (a, b)}
    by_guid = {}
    for row in headers:
        if row['guid'] not in referenced:
            continue
        header = dict(guid=row['guid'], typeName=row['type_name'], name=row['name'],
            attributes=dict(qualifiedName=row['qualified_name']), status=row['status'])
        if row['guid'] in by_guid and by_guid[row['guid']] != header:
            raise ValueError('Conflicting immutable entity headers')
        by_guid[row['guid']] = header
    if set(by_guid) != referenced:
        raise ValueError('Missing collected lineage entity header')
    return dict(baseEntityGuid=root_guid, lineageDirection='OUTPUT', lineageDepth=0,
        guidEntityMap={key: by_guid[key] for key in sorted(by_guid)},
        relations=[dict(fromEntityId=a, toEntityId=b, relationshipId=r) for a, b, r in sorted(triples)])
