# Agent graph (Mermaid)

```mermaid
graph TD;
        __start__([<p>__start__</p>]):::first
        route_node(route_node)
        plan_node(plan_node)
        sql_node(sql_node)
        rag_node(rag_node)
        finalize_node(finalize_node)
        __end__([<p>__end__</p>]):::last
        __start__ --> route_node;
        plan_node --> sql_node;
        rag_node --> finalize_node;
        route_node -.-> finalize_node;
        route_node -.-> plan_node;
        route_node -.-> rag_node;
        route_node -.-> sql_node;
        sql_node -.-> finalize_node;
        sql_node -.-> rag_node;
        finalize_node --> __end__;
        classDef default fill:#f2f0ff,line-height:1.2
        classDef first fill-opacity:0
        classDef last fill:#bfb6fc
```