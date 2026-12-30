/* The same steps as summary.mend, with strtod for reading numbers and printf for writing them. */
#include "input.h"

#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct { uint8_t *bytes; size_t used, size; } Text;

typedef struct {
  Text name;
  int64_t numbers, empty, others;
  double total, lost, smallest, largest;
} Column;

typedef struct { Column *columns; size_t count, size; } Table;

static enum { START, INSIDE, QUOTED, QUOTE, RETURN } state = START;
static int header = 1;
static size_t column = 0;
static int64_t line = 1, quote_line = 0;

static void *enlarged(void *old, size_t size) {
  void *new = realloc(old, size);
  if (!new) {
    perror("summary");
    exit(1);
  }
  return new;
}

static void add(Text *text, uint8_t byte) {
  if (text->used == text->size) {
    text->size = text->size ? 2 * text->size : 64;
    text->bytes = enlarged(text->bytes, text->size);
  }
  text->bytes[text->used++] = byte;
}

static int only_blanks(const Text *text) {
  for (size_t i = 0; i < text->used; i++)
    if (text->bytes[i] != ' ' && text->bytes[i] != '\t') return 0;
  return 1;
}

/* strtod also takes words such as inf and 0x10, so look at the bytes first. */
static int read_number(Text *cell, double *x) {
  size_t from = 0, end = cell->used;
  while (cell->bytes[from] == ' ' || cell->bytes[from] == '\t') from++;
  while (cell->bytes[end - 1] == ' ' || cell->bytes[end - 1] == '\t') end--;
  for (size_t i = from; i < end; i++) {
    uint8_t byte = cell->bytes[i];
    if (!(byte >= '0' && byte <= '9') && byte != '.' && byte != '-' && byte != '+' && byte != 'e' && byte != 'E') return 0;
  }
  add(cell, 0);
  cell->bytes[end] = 0;
  char *stop;
  *x = strtod((char *)cell->bytes + from, &stop);
  return stop == (char *)cell->bytes + end && isfinite(*x);
}

static void add_cell(Column *c, Text *cell) {
  double x;
  if (only_blanks(cell)) {
    c->empty++;
  } else if (!read_number(cell, &x)) {
    c->others++;
  } else {
    c->numbers++;
    if (x < c->smallest) c->smallest = x;
    if (x > c->largest) c->largest = x;
    double next = c->total + x;
    c->lost += fabs(c->total) >= fabs(x) ? (c->total - next) + x : (x - next) + c->total;
    c->total = next;
  }
}

static void end_cell(Table *table, Text *cell) {
  if (header) {
    if (table->count == table->size) {
      table->size = table->size ? 2 * table->size : 16;
      table->columns = enlarged(table->columns, table->size * sizeof(Column));
    }
    table->columns[table->count++] = (Column){.name = *cell, .smallest = INFINITY, .largest = -INFINITY};
    *cell = (Text){0};
  } else {
    if (column >= table->count) refuse(0, line);
    add_cell(&table->columns[column], cell);
  }
  column++;
  state = START;
  cell->used = 0;
}

static void end_line(Table *table, Text *cell) {
  if (state == INSIDE && cell->used && cell->bytes[cell->used - 1] == '\r' && !--cell->used) state = START;
  if (state == START && !column) return;
  end_cell(table, cell);
  if (!header)
    while (column < table->count) table->columns[column++].empty++;
  header = 0;
  column = 0;
}

static void read_part(const uint8_t *bytes, int64_t count, Table *table, Text *cell) {
  for (int64_t i = 0; i < count; i++) {
    uint8_t byte = bytes[i];
    if (state == QUOTED) {
      if (byte == '"') state = QUOTE;
      else add(cell, byte);
    } else if (state == QUOTE && byte == '"') {
      add(cell, byte);
      state = QUOTED;
    } else if (byte == '\n') {
      end_line(table, cell);
    } else if (byte == ',' && state != RETURN) {
      end_cell(table, cell);
    } else if (state >= QUOTE) {
      if (state == RETURN || byte != '\r') refuse(1, line);
      state = RETURN;
    } else if (byte == '"' && state == START) {
      state = QUOTED;
      quote_line = line;
    } else {
      add(cell, byte);
      state = INSIDE;
      if (header && !column && cell->used == 3 && !memcmp(cell->bytes, "\xef\xbb\xbf", 3)) {
        cell->used = 0;
        state = START;
      }
    }
    line += byte == '\n';
  }
}

static void write_name(const Text *name) {
  int quoted = 0;
  for (size_t i = 0; i < name->used; i++) quoted |= name->bytes[i] && strchr(",\"\r\n", name->bytes[i]) != NULL;
  if (quoted) putchar('"');
  for (size_t i = 0; i < name->used; i++) {
    if (quoted && name->bytes[i] == '"') putchar('"');
    putchar(name->bytes[i]);
  }
  if (quoted) putchar('"');
}

static void write_fraction(double x) {
  char text[40];
  int digits = 0;
  do snprintf(text, sizeof text, "%.*e", digits, x);
  while (isfinite(x) && strtod(text, NULL) != x && digits++ < 17);
  int power = isfinite(x) && x != 0 ? atoi(strchr(text, 'e') + 1) : 0;
  if (power >= -4 && power < 16) snprintf(text, sizeof text, "%.*f", digits > power ? digits - power : 0, x);
  printf(",%s", text);
}

int main(void) {
  static uint8_t bytes[65536];
  Table table = {0};
  Text cell = {0};
  int64_t count;
  while ((count = read_input(bytes, sizeof bytes)) > 0) read_part(bytes, count, &table, &cell);
  if (state == QUOTED) refuse(2, quote_line);
  end_line(&table, &cell);
  puts("column,numbers,empty,other,sum,average,smallest,largest");
  for (size_t i = 0; i < table.count; i++) {
    Column *c = &table.columns[i];
    write_name(&c->name);
    printf(",%lld,%lld,%lld", (long long)c->numbers, (long long)c->empty, (long long)c->others);
    if (!c->numbers) {
      puts(",,,,");
      continue;
    }
    double total = isfinite(c->total) ? c->total + c->lost : c->total;
    write_fraction(total);
    double average = total / (double)c->numbers;
    // The total is rounded, so the average can be just outside of the numbers.
    if (isfinite(total) && average < c->smallest) average = c->smallest;
    if (isfinite(total) && average > c->largest) average = c->largest;
    write_fraction(average);
    write_fraction(c->smallest);
    write_fraction(c->largest);
    putchar('\n');
  }
  return 0;
}
