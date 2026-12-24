cdef bint is_uuid(str text, Py_ssize_t start, Py_ssize_t length)


cdef class RouteURL:
    cdef readonly str url
    cdef readonly dict slugs
    cdef list _slugs
    cdef str _after
    cdef tuple build(self, dict variables, bint qstring)
