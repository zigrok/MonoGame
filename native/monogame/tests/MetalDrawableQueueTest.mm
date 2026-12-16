// MonoGame - Copyright (C) MonoGame Foundation, Inc
// This file is subject to the terms and conditions defined in
// file 'LICENSE.txt', which is part of this source code package.
//
// clang++ -std=c++17 -fobjc-arc -framework Foundation -framework QuartzCore \
//   -framework Metal MetalDrawableQueueTest.mm -o /tmp/drawable-test && /tmp/drawable-test

#import <Foundation/Foundation.h>
#include "../metal/MGMetalDrawableQueue.h"
#include <cassert>

// Supply only the selectors used by the queue. The test controls the exact
// point at which the compositor releases a drawable, with no real display.
@interface TestSurface : NSObject
@property(nonatomic) NSUInteger width;
@property(nonatomic) NSUInteger height;
@end
@implementation TestSurface
- (id<MTLTexture>)texture { return (id<MTLTexture>)self; }
@end

@interface TestLayer : NSObject
@property(nonatomic, strong) TestSurface* surface;
@property(nonatomic, strong) dispatch_semaphore_t entered;
@property(nonatomic, strong) dispatch_semaphore_t resume;
@property(nonatomic, strong) dispatch_semaphore_t finished;
@property(atomic) int calls;
@end
@implementation TestLayer
- (id)init
{
    if ((self = [super init]))
    {
        _surface = [TestSurface new];
        _surface.width = 800;
        _surface.height = 500;
        _entered = dispatch_semaphore_create(0);
        _resume = dispatch_semaphore_create(0);
        _finished = dispatch_semaphore_create(0);
    }
    return self;
}

- (id<CAMetalDrawable>)nextDrawable
{
    self.calls++;
    dispatch_semaphore_signal(_entered);
    dispatch_semaphore_wait(_resume, DISPATCH_TIME_FOREVER);
    dispatch_semaphore_signal(_finished);
    return (id<CAMetalDrawable>)_surface;
}
@end

static dispatch_time_t deadline()
{
    return dispatch_time(DISPATCH_TIME_NOW, 2 * NSEC_PER_SEC);
}

int main()
{
    @autoreleasepool
    {
        TestLayer* blocked = [TestLayer new];
        TestLayer* current = [TestLayer new];
        {
            MGMetalDrawableQueue queue;
            queue.Request((CAMetalLayer*)blocked);
            assert(dispatch_semaphore_wait(blocked.entered, deadline()) == 0);
            for (int frame = 0; frame < 60; ++frame)
            {
                queue.Request((CAMetalLayer*)blocked);
                assert(queue.Take(800, 500, DISPATCH_TIME_NOW) == nil);
            }
            dispatch_semaphore_signal(blocked.resume);
            assert(queue.Take(800, 500, deadline()) == (id<CAMetalDrawable>)blocked.surface);
            assert(blocked.calls == 1);
            assert(queue.Take(800, 500, DISPATCH_TIME_NOW) == nil);

            // Discard the old size on resize.
            queue.Request((CAMetalLayer*)current);
            dispatch_semaphore_signal(current.resume);
            assert(queue.Take(1280, 720, deadline()) == nil);
            current.surface.width = 1280;
            current.surface.height = 720;
            queue.Request((CAMetalLayer*)current);
            dispatch_semaphore_signal(current.resume);
            assert(queue.Take(1280, 720, deadline()) == (id<CAMetalDrawable>)current.surface);

            // Replacing a window or destroying the host must not join a
            // blocked worker or let its late result enter the new window.
            assert(dispatch_semaphore_wait(blocked.finished, deadline()) == 0);
            queue.Request((CAMetalLayer*)blocked);
            assert(dispatch_semaphore_wait(blocked.entered, deadline()) == 0);
            queue.Reset();
            queue.Request((CAMetalLayer*)current);
            dispatch_semaphore_signal(current.resume);
            assert(queue.Take(1280, 720, deadline()) == (id<CAMetalDrawable>)current.surface);
        }
        dispatch_semaphore_signal(blocked.resume);
        assert(dispatch_semaphore_wait(blocked.finished, deadline()) == 0);
    }
}
