/* Three segments share the first page: variables, constants and more variables. */
PHDRS {
    first PT_LOAD FLAGS(6);
    constants PT_LOAD FLAGS(4);
    second PT_LOAD FLAGS(6);
    code PT_LOAD FLAGS(5);
}

SECTIONS {
    . = 0x500020;
    .before : { *(.before) } :first
    .ones : { *(.ones) } :constants
    .after : { *(.after) *(.last) } :second
    . = 0x510000;
    .text : { *(.text .text.*) } :code
    /DISCARD/ : { *(.comment) *(.note*) }
}
