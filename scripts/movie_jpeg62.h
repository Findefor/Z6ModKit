/* Optional header for the hash-pinned LP64 libjpeg-turbo 3.1.1 ABI 62
 * binary on the offline Mac. Normal builds use the system jpeglib.h.
 * Only fields accessed by the pinned encoder are named here. */
#include <stddef.h>
#include <stdint.h>
#define JMSG_LENGTH_MAX 200
#define TRUE 1
#define FALSE 0
#define JCS_YCbCr 3
typedef uint8_t *JSAMPROW;
typedef struct { struct jpeg_error_mgr *err; } *j_common_ptr;
struct jpeg_error_mgr {
    void (*error_exit)(j_common_ptr);
    void (*emit_message)(j_common_ptr, int);
    void (*output_message)(j_common_ptr);
    void (*format_message)(j_common_ptr, char *);
    uint8_t reserved[256];
};
typedef struct { int id, index, h_samp_factor, v_samp_factor; } FirstComponent;
typedef struct jpeg_compress_struct {
    struct jpeg_error_mgr *err;
    uint8_t first[40];
    unsigned image_width, image_height;
    int input_components, in_color_space;
    uint8_t settings[24];
    FirstComponent *comp_info;
    uint8_t tables[192];
    int write_JFIF_header;
    uint8_t state[228];
} *j_compress_ptr;
_Static_assert(sizeof(struct jpeg_compress_struct) == 520 &&
               offsetof(struct jpeg_compress_struct, write_JFIF_header) == 288, "unexpected JPEG ABI");
struct jpeg_error_mgr *jpeg_std_error(struct jpeg_error_mgr *);
void jpeg_CreateCompress(j_compress_ptr, int, size_t);
#define jpeg_create_compress(p) jpeg_CreateCompress(p, 62, sizeof(*(p)))
void jpeg_set_defaults(j_compress_ptr);
void jpeg_set_colorspace(j_compress_ptr, int);
void jpeg_add_quant_table(j_compress_ptr, int, const unsigned *, int, int);
void jpeg_mem_dest(j_compress_ptr, unsigned char **, unsigned long *);
void jpeg_start_compress(j_compress_ptr, int);
unsigned jpeg_write_scanlines(j_compress_ptr, JSAMPROW *, unsigned);
void jpeg_finish_compress(j_compress_ptr);
void jpeg_destroy_compress(j_compress_ptr);
