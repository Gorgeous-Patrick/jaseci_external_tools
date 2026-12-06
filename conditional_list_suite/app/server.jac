node RegionLink {
    has value: int, continue_walk: bool;
}
edge RegionNext {}

walker ConditionalList {
    has total: int = 0;
    can step with RegionLink entry {
        self.total += here.value;
        report self.total;
        if here.continue_walk {
            visit [->:RegionNext:->[?:RegionLink]];
        }
    }
}
