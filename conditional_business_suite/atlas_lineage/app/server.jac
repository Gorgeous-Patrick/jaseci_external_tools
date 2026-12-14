"""Atlas V2 dataset-root OUTPUT/depth0 over real typed relationships.

Entry-only FIFO visits preserve unbounded lineage map/set results for the
immutable valid below-cap subset. Upstream DFS query order is not promised.
"""
import from assemble { assemble }
node AtlasDataset {
    has key: str, guid: str, type_name: str, name: str, qualified_name: str, status: str;
}
node AtlasProcess {
    has key: str, guid: str, type_name: str, name: str, qualified_name: str, status: str;
}
edge AtlasProcessInput { has key: str, guid: str, process_guid: str, dataset_guid: str; }
edge AtlasProcessOutput { has key: str, guid: str, process_guid: str, dataset_guid: str; }
edge SuiteEntry {}

walker AtlasLineageCollect {
    has seen: set[str] = set(), headers: list[dict] = [], relations: list[dict] = [];
    can dataset with AtlasDataset entry {
        if here.guid in self.seen { return; }
        self.seen.add(here.guid);
        self.headers.append({"guid": here.guid, "type_name": here.type_name,
            "name": here.name, "qualified_name": here.qualified_name, "status": here.status});
        visit [edge <-:AtlasProcessInput:<-];
    }
    can input_relation with AtlasProcessInput entry {
        self.relations.append({"fromEntityId": here.dataset_guid,
            "toEntityId": here.process_guid, "relationshipId": here.guid});
    }
    can process with AtlasProcess entry {
        self.headers.append({"guid": here.guid, "type_name": here.type_name,
            "name": here.name, "qualified_name": here.qualified_name, "status": here.status});
        visit [edge ->:AtlasProcessOutput:->];
    }
    can output_relation with AtlasProcessOutput entry {
        self.relations.append({"fromEntityId": here.process_guid,
            "toEntityId": here.dataset_guid, "relationshipId": here.guid});
    }
}
walker AtlasLineageRead {
    can read with AtlasDataset entry {
        collected = AtlasLineageCollect();
        collected spawn here;
        report assemble(here.guid, collected.headers, collected.relations);
    }
}
